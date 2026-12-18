# Atelier 2 – Ingestion des données GitHub de Next.js

Cet atelier prolonge la modélisation dimensionnelle réalisée à l’atelier 1 pour suivre les bugs de [Next.js](https://github.com/vercel/next.js). Le script Python collecte les données publiques du dépôt `vercel/next.js` et produit sept fichiers Parquet dans `data/raw/`. Un second script charge ces fichiers dans le schéma `raw` de DuckDB, sans transformation métier.

## Outil de collecte et sources

J’ai choisi l’[API REST de GitHub](https://docs.github.com/fr/rest) pour récupérer les données au format JSON. Le script utilise Requests pour les appels HTTP et la pagination, puis PyArrow pour écrire les fichiers Parquet.

Chaque ligne correspond à un objet renvoyé par l’API. Le script extrait quelques champs, dont l’identifiant, et conserve l’objet complet dans la colonne `raw_json`. Aucun filtre métier n’est appliqué.

Le tableau présente les chemins relatifs à `https://api.github.com` et les volumes obtenus le 18 décembre 2026.

| Source | Chemin REST | Données collectées | Pages max. | Lignes |
|---|---|---|---:|---:|
| `issues` | `/repos/vercel/next.js/issues` | Issues et pull requests ouvertes ou fermées | 20 | 2 000 |
| `issue_comments` | `/repos/vercel/next.js/issues/comments` | Commentaires et auteurs | 10 | 1 000 |
| `issue_events` | `/repos/vercel/next.js/issues/events` | Événements liés aux issues et aux pull requests | 10 | 1 000 |
| `labels` | `/repos/vercel/next.js/labels` | Libellés du dépôt | 2 | 89 |
| `releases` | `/repos/vercel/next.js/releases` | Versions publiées | 5 | 500 |
| `contributors` | `/repos/vercel/next.js/contributors` | Contributeurs et nombre de contributions | 5 | 420 |
| `repository` | `/repos/vercel/next.js` | Métadonnées du dépôt | 1 | 1 |
| **Total** | | | | **5 010** |

## Reconstruire la base DuckDB

Les sept fichiers Parquet sont versionnés dans le dépôt. Ils suffisent pour reproduire les résultats du 18 décembre 2026, sans jeton GitHub ni nouvelle collecte. J’ai testé les commandes suivantes avec Python 3.13.7 et DuckDB 1.5.6 sous Windows, depuis Git Bash à la racine du dépôt.

### Préparer l’environnement

```bash
python -m venv .venv
source .venv/Scripts/activate
python -m pip install -r requirements.txt
```

### Charger les fichiers Parquet

La première commande compte les lignes de chaque fichier en mémoire. La seconde crée la base locale `data/nextjs.duckdb` et charge les données.

```bash
python scripts/load_duckdb.py --check
python scripts/load_duckdb.py
```

Le script crée le schéma `raw` et une table physique par fichier. Par exemple, `data/raw/issues.parquet` alimente `raw.issues`. Chaque table reprend toutes les colonnes du fichier, y compris `raw_json`.

Les sept tables sont remplacées dans une seule transaction. Si un chargement échoue, le script annule les modifications de la transaction. La base et son journal d’écriture sont exclus de Git.

### Vérifier le chargement

J’ai comparé les noms, l’ordre et les types des colonnes, puis les lignes dans les deux sens avec `EXCEPT ALL`. Cette comparaison tient compte des doublons et de toutes les colonnes. Voici la requête utilisée pour repérer les lignes du fichier absentes de la table `raw.issues`.

```sql
SELECT * FROM read_parquet('data/raw/issues.parquet')
EXCEPT ALL
SELECT * FROM raw.issues;
```

J’ai ensuite inversé les deux sélections pour rechercher les lignes supplémentaires et répété le contrôle sur chaque source.

| Contrôle | Résultat |
|---|---|
| Tables physiques dans le schéma `raw` | 7 sur 7 |
| Structures identiques aux fichiers Parquet | 7 sur 7 |
| Nombre total de lignes | 5 010 dans les fichiers et 5 010 dans DuckDB |
| Lignes manquantes ou supplémentaires | 0 dans les deux sens |

J’ai relancé le chargement avec les mêmes fichiers pour vérifier son idempotence. Les sept tables contenaient toujours **5 010 lignes au total**, sans aucune différence avec les fichiers Parquet.

## Relancer la collecte GitHub (facultatif)

Une nouvelle collecte remplace les fichiers locaux et peut modifier les résultats. Pour conserver l’échantillon versionné pendant un essai, utiliser l’option `--sample`.

L’authentification est facultative. Pour enchaîner les tests et la collecte, j’ai utilisé un jeton GitHub limité à la lecture des dépôts publics. La commande suivante masque la saisie du jeton dans le terminal.

```bash
read -rsp "Jeton GitHub : " GITHUB_TOKEN
echo
export GITHUB_TOKEN
```

### Lancer le script

Pour générer les sept fichiers dans `data/raw/`, exécuter la commande suivante. Chaque fichier existant est remplacé après écriture réussie de la nouvelle version.

```bash
python scripts/collect_github.py
```

Pour afficher la configuration, tester la collecte ou relancer une seule source, le script propose aussi les commandes suivantes.

| Commande | Effet |
|---|---|
| `python scripts/collect_github.py --list` | Affiche les sources et les plafonds de pagination sans appeler l’API. |
| `python scripts/collect_github.py --sample` | Écrit une page par source dans `data/sample/` sans modifier les fichiers de `data/raw/`. |
| `python scripts/collect_github.py --source issue_comments` | Met à jour uniquement `data/raw/issue_comments.parquet`. |

Après la collecte, retirer le jeton de la session si celui-ci a été utilisé.

```bash
unset GITHUB_TOKEN
```

## Contrôles et limites de la collecte

Le script demande jusqu’à 100 éléments par page et limite le nombre de pages par source. Les volumes peuvent donc varier d’une exécution à l’autre. Les issues sont triées par date de dernière modification décroissante et les commentaires par date de création décroissante.

Lors du premier essai, les 1 000 commentaires récupérés dataient de 2016. Aucun ne correspondait aux éléments collectés dans `issues`. Après avoir inversé le tri des commentaires pour récupérer les plus récents, **994 commentaires sur 1 000** ont pu être rattachés à une issue ou à une pull request de l’échantillon.

Les contrôles ont porté sur la lecture des sept fichiers, la validité des 5 010 objets JSON et la concordance de leurs identifiants avec la colonne `id`. Aucun identifiant nul ou dupliqué n’a été relevé au sein d’une même source.

Les 2 000 lignes de `issues` comprennent 288 issues et 1 712 pull requests. Parmi les 288 issues, 11 portent le label `bug`. L’échantillon ne permet donc pas de dénombrer tous les bugs du projet. Les pull requests sont conservées dans les données brutes pour permettre un filtrage ultérieur.

Les descriptions et commentaires publics sont conservés sans masquage. Ils peuvent contenir des coordonnées ou des chemins locaux partagés par les contributeurs.
