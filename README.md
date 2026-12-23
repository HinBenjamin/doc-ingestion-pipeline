# doc-ingestion-pipeline

Prépare des documents réglementaires pour la recherche : il lit des PDF et des listes officielles, puis publie des fichiers propres où chaque texte et chaque chiffre garde sa source.

## Les deux dépôts

| Dépôt | Rôle |
|---|---|
| [doc-ingestion-pipeline](https://github.com/HinBenjamin/doc-ingestion-pipeline) | **Prépare** : lit les PDF et les listes officielles, sans réseau, et publie des fichiers propres. |
| [secure-rag-router](https://github.com/HinBenjamin/secure-rag-router) | **Montre** : le site de recherche, le registre des valeurs et les réponses de l'IA, selon les droits de chacun. |

Démo en ligne, sans compte : [registre des nitrosamines](https://huggingface.co/spaces/BenjH11/registre-nitrosamines) (données publiques figées, non officielle).

## Ce que fait ce dépôt

- **Lecture des PDF** : texte, tableaux, titre, référence et date. Un tableau douteux est signalé « à vérifier sur le PDF ».
- **Lecture des listes officielles** de nitrosamines : Santé Canada, FDA et EMA. Un fichier mal enregistré est mis de côté et l'agence garde sa version précédente.
- **Comparaison** : les mêmes substances réunies d'une liste à l'autre, jamais par simple ressemblance, et les changements d'une version à la suivante.
- **Publication** : tout est prêt, ou rien ne change. Le site garde la version précédente en cas d'échec.

Fichiers publiés dans `data/published/current/` :

| Fichier | Contenu |
|---|---|
| `corpus.jsonl` | un morceau de texte par ligne, avec sa page (`fichier.pdf#page=N`) |
| `documents.jsonl` | un document par ligne : référence (`reference`), date et section de synthèse (`summary`) extraite telle quelle |
| `valeurs.jsonl` | une limite par ligne, avec l'agence, la version et la ligne exacte de la liste |
| `changements.jsonl` | les changements d'une version à l'autre |

## Démarrage

Prérequis : Python 3.12+ et [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ingest build --inbox data/inbox
```

Avec des PDF, le premier lancement télécharge les modèles de lecture de Docling (plusieurs centaines de Mo). L'image Docker les contient déjà et fonctionne sans réseau.

### Boîte de dépôt

```
data/inbox/
  public/             PDF lisibles par tous les comptes
  interne/            PDF internes
  admin/              PDF restreints
  listes/sc/          listes de Santé Canada (.xlsx)
  listes/fda/         listes de la FDA (.html)
  listes/ema/         listes de l'EMA (.xlsx)
  metadonnees.csv     (facultatif) fichier,titre,reference,date : corrige un champ mal lu
  nitrosamines.csv    (facultatif) nom,cas,autres_noms : réunit deux noms d'une même molécule
```

- Le sous-dossier fixe le niveau d'accès. Un PDF ailleurs est ignoré et signalé dans le rapport.
- Titre, référence et date sont lus dans les 3 premières pages. Un champ introuvable devient un avertissement ; une date introuvable vaut « s.d. ».
- Le nom d'une liste commence par la date de sa version : `2026-09-24-fda.html`. Où trouver chaque liste : [guide du registre](https://github.com/HinBenjamin/secure-rag-router/blob/main/docs/passation/guide-registre.md).

## Tests

```bash
uv run pytest -q            # tests rapides
uv run pytest -q -m slow    # tests qui chargent Docling
```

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

**Le profil Anses, exemple d'adaptation à un client :** `src/ingest/profils/anses.toml` traite les avis de l'Anses (version livrée : tag `anses-1.1.0`). Le jeu de test est fait de ces avis. Le préparer avec leur profil, sinon les conclusions sont coupées au premier intertitre :

```bash
PROFIL=anses uv run ingest build --variant docling
```

## Résultats mesurés

- **PDF** : sur 39 avis, 100 % des pages attendues retrouvées par mots-clés (11 questions) et aucun tableau faux non signalé.
- **Registre** : 109 changements annoncés sur 109 retrouvés, aucune limite fausse sans signalement, aucune molécule fusionnée à tort.
- **Objectif manqué** : 15 paires « même molécule » reconnues sur 18 (83 %, pour 90 % visés). Avec 4 lignes dans `nitrosamines.csv`, on arrive à 18 sur 18 ; ces lignes restent à valider par une équipe réglementaire.

Détail et méthode : [RESULTS.md](RESULTS.md).

## Limites

- Les PDF, les listes et les fichiers produits (`data/`, `reports/`) ne sont jamais versionnés : il faut les déposer soi-même.
- `manifest.csv` liste des avis de l'Anses copiés sur d'autres sites, car anses.fr bloque les robots et le pipeline ne contourne pas ce contrôle. Leurs conditions de réutilisation sont à vérifier avant toute diffusion.
- `sources-hal.csv` liste 31 avis pris sur HAL, sous licence CC BY-NC-ND 4.0 : usage non commercial, fichiers non modifiés.
- Les tests ne tournent pas encore automatiquement sur GitHub.

## Documentation

- [Installation et exploitation](https://github.com/HinBenjamin/secure-rag-router/blob/main/docs/passation/exploitation.md), pour l'équipe informatique.
- [Document de conception](https://github.com/HinBenjamin/secure-rag-router/blob/main/docs/superpowers/specs/2026-12-17-doc-ingestion-pipeline-design.md).
- [Notes sur la lecture des PDF](notes/extraction.md).

## Licence

Code sous licence [MIT](LICENSE). Les documents et listes cités restent soumis aux conditions de leurs éditeurs.
