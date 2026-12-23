# doc-ingestion-pipeline

Transforme des documents PDF en deux fichiers lus par [secure-rag-router](https://github.com/HinBenjamin/secure-rag-router) :

- `corpus.jsonl` : un morceau de texte par ligne, avec sa page (`fichier.pdf#page=N`) ;
- `documents.jsonl` : un document par ligne, avec sa référence (`reference`), sa date et sa section de synthèse (`summary`) extraite telle quelle.

Ce qui est propre à un type de document (motif de la référence, règle du titre, section de synthèse) vient d'un **profil** : voir « Profils ». Le profil `anses` traite les avis de l'Anses (version livrée : tag `anses-1.1.0`).

Conception : [document de conception](https://github.com/HinBenjamin/secure-rag-router/blob/main/docs/superpowers/specs/2026-12-17-doc-ingestion-pipeline-design.md).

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

Le jeu de test est fait d'avis de l'Anses : le préparer avec leur profil, sinon les conclusions sont coupées au premier intertitre (règle générique) :

```bash
PROFIL=anses uv run ingest build --variant docling
```

Les PDF du pilote sont des avis ANSES publics, téléchargés depuis des copies hébergées par actu-environnement.com, eurofins.com et agriculture.gouv.fr : anses.fr protège ses fichiers par un contrôle anti-robot (CrowdSec) que le pipeline ne contourne pas. Pour un vrai déploiement, les documents viendraient du stockage interne du client. Les PDF peuvent aussi être déposés à la main dans `data/raw/` : `fetch` garde un fichier déjà présent.

Licence de réutilisation des avis ANSES : à vérifier et à noter ici avant toute diffusion.

## Boîte de dépôt (phase 2)

```
inbox/
  public/     documents lisibles par tous les comptes
  interne/    documents internes
  admin/      documents restreints
  metadonnees.csv   (facultatif) fichier,titre,reference,date — corrige un champ mal lu (l'ancienne colonne « saisine » est encore lue)
```

- Le sous-dossier fixe le niveau d'accès. Un PDF ailleurs est ignoré et signalé dans le rapport.
- Titre, référence et date sont lus dans les 3 premières pages. Un champ introuvable devient un avertissement ; une date introuvable vaut « s.d. ».
- `sources-hal.csv` liste les 31 avis pris sur HAL (anses.hal.science), l'archive ouverte où l'ANSES dépose ses avis, sous licence CC BY-NC-ND 4.0 (usage non commercial, fichiers non modifiés). Les PDF ne sont pas versionnés.

## Profils

`PROFIL=anses` choisit un profil livré (`src/ingest/profils/`) ; `PROFIL_PATH=/chemin/client.toml` choisit le fichier d'un client (prioritaire). Sans rien : `generique` (pas de référence, premier titre, synthèse = section « Conclusion », « Synthèse » ou « Résumé »). Une clé absente prend la valeur de `generique.toml` ; une clé inconnue ou un motif invalide arrête la préparation. Le même fichier peut porter les sections `[interface]` et `[ia]` lues par le site.

```toml
[reference]
motif = '(?i)\bréf\.?\s*(\d{4})-(\d{3})\b'   # groupes repris par format
format = "{1}-{2}"
introuvable = "référence introuvable"

[resume]
titres = ["synthese"]        # mots des intertitres, sans accents
fin = "intertitre"           # ou "majuscules" : jusqu'au prochain titre tout en capitales
introuvable = "synthèse introuvable"
```

## Licence

Code sous licence [MIT](LICENSE). Les avis cités et leurs extraits restent soumis à la licence de leurs éditeurs.
