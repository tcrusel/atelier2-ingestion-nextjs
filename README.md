# atelier2-ingestion-nextjs
Ingestion des données GitHub de Next.js au format Parquet et chargement dans DuckDB — Atelier 2 Architecture décisionnelle.

## Objectif

Cet atelier fait suite à l'atelier 1 de modélisation dimensionnelle consacré au projet open source Next.js.

L'objectif est de collecter les données GitHub nécessaires au suivi des bugs, de les stocker au format Parquet, puis de les charger sans transformation métier dans une base DuckDB, au sein d'un schéma `raw`.

## Technologies retenues

- **Python** : automatisation de la collecte et du chargement.
- **GitHub REST API** : récupération des données publiques du projet Next.js.
- **Requests** : appels HTTP vers l'API GitHub.
- **PyArrow** : génération des fichiers Parquet.
- **DuckDB** : stockage et interrogation des données brutes.
- **Git / GitHub** : versionnement des scripts et des fichiers produits.

## Sources de données

Dépôt source : https://github.com/vercel/next.js

API utilisée : https://api.github.com

| Source | Endpoint REST | Description |
|---|---|---|
| `issues` | `/repos/vercel/next.js/issues` | Issues, statuts, dates et informations associées |
| `issue_comments` | `/repos/vercel/next.js/issues/comments` | Commentaires et auteurs |
| `issue_events` | `/repos/vercel/next.js/issues/events` | Historique des événements |
| `labels` | `/repos/vercel/next.js/labels` | Labels du dépôt |
| `releases` | `/repos/vercel/next.js/releases` | Versions publiées |
| `contributors` | `/repos/vercel/next.js/contributors` | Contributeurs du projet |
| `repository` | `/repos/vercel/next.js` | Métadonnées générales du dépôt |

Les données seront récupérées au format JSON via l'API REST, puis enregistrées au format Parquet.

Elles seront conservées dans leur structure brute, sans filtrage métier ni calcul des indicateurs.

La collecte des issues devra inclure les états ouverts et fermés. Les pull requests éventuellement retournées par l'API seront conservées dans les données brutes et exclues lors des transformations ultérieures.

## Stockage des données

Les fichiers Parquet seront placés dans le répertoire `data/raw/`.

Ils seront ensuite chargés dans DuckDB au sein du schéma `raw`, avec une table correspondant à chaque source.

Cette première couche constitue la zone brute de l'entrepôt décisionnel. Les transformations destinées à alimenter les tables de faits et les dimensions seront réalisées ultérieurement.