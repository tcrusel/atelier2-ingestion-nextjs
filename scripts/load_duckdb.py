"""Charge les sept fichiers Parquet de Next.js dans le schéma raw de DuckDB."""

import argparse
import sys
from pathlib import Path

import duckdb

DATA = Path(__file__).resolve().parents[1] / "data"
DATABASE = DATA / "nextjs.duckdb"
TABLES = (
    "issues",
    "issue_comments",
    "issue_events",
    "labels",
    "releases",
    "contributors",
    "repository",
)


def check_files(files):
    """Lit les volumes des Parquet sans ouvrir la base sur disque."""
    total = 0
    with duckdb.connect(":memory:") as con:
        for name, path in files.items():
            count = con.execute(
                "SELECT count(*) FROM read_parquet(?)", [str(path)]
            ).fetchone()[0]
            print(f"{name}.parquet : {count} lignes")
            total += count
    print(f"Contrôle : {len(files)} fichiers, {total} lignes")


def load_files(files):
    """Remplace les tables ensemble pour éviter un chargement partiel."""
    counts = {}
    with duckdb.connect(str(DATABASE)) as con:
        con.execute("BEGIN TRANSACTION")
        try:
            con.execute("CREATE SCHEMA IF NOT EXISTS raw")
            for name, path in files.items():
                # Les noms de tables proviennent de la liste fixe TABLES.
                con.execute(
                    f'CREATE OR REPLACE TABLE raw."{name}" AS '
                    'SELECT * FROM read_parquet(?)',
                    [str(path)],
                )
                counts[name] = con.execute(
                    f'SELECT count(*) FROM raw."{name}"'
                ).fetchone()[0]
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise

    for name, count in counts.items():
        print(f"raw.{name} : {count} lignes")
    print(f"Bilan : {len(counts)} tables, {sum(counts.values())} lignes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compter les lignes des Parquet sans créer ni modifier la base",
    )
    args = parser.parse_args()
    files = {name: DATA / "raw" / f"{name}.parquet" for name in TABLES}
    missing = [path.name for path in files.values() if not path.is_file()]
    if missing:
        parser.error("Fichiers absents : " + ", ".join(missing))

    try:
        if args.check:
            check_files(files)
        else:
            load_files(files)
    except (duckdb.Error, OSError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
