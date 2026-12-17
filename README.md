# doc-ingestion-pipeline

Transforme les avis ANSES (PDF) en deux fichiers lus par [secure-rag-router](../rag_fast) :

- `corpus.jsonl` : un morceau de texte par ligne, avec sa page (`fichier.pdf#page=N`) ;
- `documents.jsonl` : un avis par ligne, avec son numéro de saisine, sa date et sa section « Conclusions et recommandations » extraite telle quelle.

Conception : `../rag_fast/docs/superpowers/specs/2026-12-17-doc-ingestion-pipeline-design.md`.

## Installation

```bash
uv sync
```

Versions résolues à l'installation : docling 2.159.1, docling-core 2.110.0, pypdf 7.4.1, pydantic 2.14.4 (Python 3.12). Au premier lancement, Docling télécharge ses modèles de mise en page et de tableaux (plusieurs centaines de Mo).

## Tests

```bash
uv run pytest -q            # tests rapides
uv run pytest -q -m slow    # tests qui chargent Docling
```

## Données

Les PDF, les sorties parsées et les corpus générés (`data/`, `reports/`) ne sont jamais commités. `manifest.csv` liste les avis avec leur URL publique.

Les PDF du pilote sont des avis ANSES publics, téléchargés depuis des copies hébergées par actu-environnement.com, eurofins.com et agriculture.gouv.fr : anses.fr protège ses fichiers par un contrôle anti-robot (CrowdSec) que le pipeline ne contourne pas. Pour un vrai déploiement, les documents viendraient du stockage interne du client. Les PDF peuvent aussi être déposés à la main dans `data/raw/` : `fetch` garde un fichier déjà présent.

Licence de réutilisation des avis ANSES : à vérifier et à noter ici avant toute diffusion.
