"""Collecte des données publiques de vercel/next.js au format Parquet."""

import argparse
import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

import pyarrow as pa
import pyarrow.parquet as pq
import requests

ROOT = Path(__file__).resolve().parents[1]
API = "https://api.github.com/repos/vercel/next.js"

# Chemin REST, plafond de pages et colonnes accessibles hors du JSON brut.
SOURCES = {
    "issues": ("/issues", 20, ("number", "state", "created_at", "updated_at", "closed_at")),
    "issue_comments": ("/issues/comments", 10, ("issue_url", "created_at", "updated_at")),
    "issue_events": ("/issues/events", 10, ("event", "created_at")),
    "labels": ("/labels", 2, ("name", "color")),
    "releases": ("/releases", 5, ("tag_name", "created_at", "published_at")),
    "contributors": ("/contributors", 5, ("login", "contributions")),
    "repository": ("", 1, ("full_name", "created_at", "updated_at")),
}


def collect(session, source, max_pages):
    path, limit, _ = SOURCES[source]
    url = API + path
    params = {"per_page": 100} if path else {}
    if source == "issues":
        params.update(state="all", sort="updated", direction="desc")

    elif source == "issue_comments":
        params.update(sort="created", direction="desc")

    records = []
    for page in range(1, min(limit, max_pages or limit) + 1):
        # Ne jamais envoyer le jeton à un autre hôte via un lien de pagination.
        target = urlsplit(url)
        if target.scheme != "https" or target.netloc != "api.github.com":
            raise ValueError("Lien de pagination inattendu")

        response = session.get(url, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        # Le dépôt est un objet unique. Les six autres sources sont des listes.
        batch = [data] if source == "repository" else data
        if not isinstance(batch, list) or any(
            not isinstance(item, dict) or item.get("id") is None for item in batch
        ):
            raise ValueError("Structure de réponse GitHub inattendue")

        records.extend(batch)
        print(f"{source} — page {page} : {len(batch)} éléments")
        url = response.links.get("next", {}).get("url")
        if not url or not batch or source == "repository":
            break
        params = None  # Le lien suivant contient déjà les paramètres.

    if not records:
        raise ValueError("Réponse vide, aucun fichier écrit")
    return records


def make_table(source, records):
    fields = ("id", *SOURCES[source][2])
    schema = pa.schema([
        (key, pa.int64() if key in {"id", "number", "contributions"} else pa.string())
        for key in fields
    ] + [("raw_json", pa.string())])

    rows = []
    for item in records:
        row = {key: item.get(key) for key in fields}
        row["raw_json"] = json.dumps(item, ensure_ascii=False)
        rows.append(row)
    return pa.Table.from_pylist(rows, schema=schema)


def save_table(table, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    # Remplacement uniquement si le nouveau fichier est entièrement écrit.
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        pq.write_table(table, temp)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=SOURCES, help="Par défaut, toutes les sources")
    parser.add_argument("--max-pages", type=int, help="Réduire le plafond par source")
    parser.add_argument("--sample", action="store_true",
                        help="Une page par source dans data/sample, sans modifier data/raw")
    parser.add_argument("--list", action="store_true", help="Afficher le plan sans requête")
    args = parser.parse_args()
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages doit être positif")

    sources = [args.source] if args.source else list(SOURCES)
    max_pages = 1 if args.sample else args.max_pages
    directory = ROOT / "data" / ("sample" if args.sample else "raw")
    if args.list:
        for name in sources:
            limit = SOURCES[name][1]
            print(f"{name} : {min(limit, max_pages or limit)} page(s) maximum")
        return 0

    failed = []
    counts = {}
    with requests.Session() as session:
        session.headers.update({
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "atelier2-ingestion-nextjs",
        })
        token = os.getenv("GITHUB_TOKEN")
        if token:
            session.headers["Authorization"] = f"Bearer {token}"

        for name in sources:
            try:
                records = collect(session, name, max_pages)
                table = make_table(name, records)
                save_table(table, directory / f"{name}.parquet")
                counts[name] = table.num_rows
            except requests.HTTPError as error:
                status = error.response.status_code
                print(f"{name} : erreur HTTP {status}", file=sys.stderr)
                failed.append(name)
                if status in (401, 403, 429):
                    break
            except (requests.RequestException, OSError, ValueError, TypeError, pa.ArrowException) as error:
                print(f"{name} : échec ({type(error).__name__})", file=sys.stderr)
                failed.append(name)

    print(f"\nBilan : {len(counts)}/{len(sources)} fichiers écrits dans data/{directory.name}")
    for name, count in counts.items():
        print(f"{name}.parquet : {count} lignes")
    if failed:
        print("Échecs :", ", ".join(failed), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
