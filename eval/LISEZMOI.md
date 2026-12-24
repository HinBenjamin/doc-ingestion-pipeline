# Questions d'évaluation

> **Scénario fictif.** Le client (« Institut Agro-Santé ») et Claire Morel sont inventés : son rôle a été joué par une IA (Claude), pour un exercice. Les questions n'ont donc été validées par aucun expert du domaine. Les avis de l'Anses et les listes des agences sont réels.

Une question par ligne dans `questions.jsonl`. Les 20 questions du pilote, rédigées à partir des PDF (pypdf) avant la tâche 13, à valider par le développeur et Claire.

Objectif : 20 questions, dont au moins 5 `motcle`, 5 `tableau` et 3 `rbac`.

| Champ | Valeur |
|---|---|
| `id` | court et unique, ex. `motcle-03` |
| `question` | ce que taperait la cellule de Claire |
| `role` | `public`, `interne` ou `admin` (qui pose la question) |
| `kind` | voir ci-dessous |
| `expected` | les pages de la bonne réponse : `{"file": "...pdf", "page": N}`, 8 au plus |

Les 4 types :
- `texte` : la réponse est dans un paragraphe. On vérifie qu'une des pages attendues sort dans les 5 premiers résultats.
- `tableau` : pareil, mais la réponse est dans un tableau.
- `motcle` : la recherche exacte doit sortir **toutes** les pages qui contiennent **tous** les termes. Vérifie avec Ctrl+F dans **chaque** PDF. Choisis des termes rares (8 pages au plus).
- `rbac` : un rôle trop bas cherche une info d'un avis réservé. `expected` = la page réservée, qui ne doit **jamais** sortir.

Accès des avis : `u46d-2-4-d.pdf` est `admin` ; `varietes-tolerantes-herbicides.pdf` et `indicateurs-risque-residus-2014.pdf` sont `interne` ; les autres sont `public`.

Les numéros de page sont ceux du lecteur PDF (la première page = 1), pas ceux imprimés en bas de page.

## Validation

Validé par Claire Morel (personnage fictif) le 17/12/2026, sans modification. À montrer pendant la démo (tâche 15) : une recherche d'un terme absent du corpus, par exemple « sulfoxaflor » (0 page dans les 8 PDF), doit afficher « Aucun résultat » et rien d'autre.

# Registre des nitrosamines (phase 3a)

`nitrosamines_eval.py` mesure le registre sur les listes déposées dans une boîte :

```bash
uv run python eval/nitrosamines_eval.py --inbox data/inbox --key eval/nitrosamines_key.jsonl
```

Code de sortie 1 si une cible de la spec (§ 6.4) est manquée. Les changements qu'aucune annonce n'explique sont listés un par un : un humain décide s'ils sont signalés à tort.

## Listes utilisées (non versionnées : `data/` est ignoré par git)

Déposées dans `data/inbox/listes/`, téléchargées le 19 et le 20/12/2026 avec l'accord du développeur. Les versions anciennes viennent des archives du web (web.archive.org). Leur date est lue dans le fichier, pas dans la date de capture.

| Fichier déposé | Source | Date de version lue dans |
|---|---|---|
| `sc/2024-12-11-appendix-1.xlsx` | capture web.archive.org du 26/01/2025 de l'annexe Excel de Santé Canada | ligne « (version: 2024-12-11) » |
| `sc/2026-03-11-appendix-1.xlsx` | canada.ca, annexe 1 « Established acceptable intake limits » | ligne « (version: 2026-03-11) » |
| `fda/2025-08-18-fda.html` | capture web.archive.org du 07/02/2026 de la page FDA | `dateModified` de la page |
| `fda/2026-03-19-fda.html` | capture web.archive.org du 12/05/2026 | `dateModified` |
| `fda/2026-08-06-fda.html` | capture web.archive.org du 08/08/2026 (servie compressée en gzip, décompressée) | `dateModified` |
| `fda/2026-09-24-fda.html` | fda.gov, page « CDER Nitrosamine Impurity Acceptable Intake Limits » | `dateModified` |

Ajoutées en phase 3b (EMA, téléchargées le 20/12/2026 avec l'accord du développeur) :

| Fichier déposé | Source | Date de version lue dans |
|---|---|---|
| `ema/2025-05-15-ema.xlsx` | capture web.archive.org 20250531042528 de l'annexe 1 de l'EMA (Rév. 9) | cellule de date en tête de l'onglet « N-nitrosamines » |
| `ema/2025-12-01-ema.xlsx` | capture web.archive.org 20260109204110 (Rév. 11) | idem |
| `ema/2026-06-01-ema.xlsx` | capture web.archive.org 20260731011917 (Rév. 13) | idem |
| `ema/2026-10-01-ema.xlsx` | ema.europa.eu, « Appendix 1: acceptable intakes established for N-nitrosamines » (Rév. 14) | idem |

Adresse de l'annexe : https://www.ema.europa.eu/en/documents/other/appendix-1-acceptable-intakes-established-n-nitrosamines_en.xlsx. Conditions de réutilisation des documents de l'EMA : à confirmer avant toute diffusion des fichiers (ils ne sont pas versionnés).

Ce qui sert de référence pour les changements :
- **FDA** : la table des révisions de la dernière page. Une révision compte si sa date est entre la première et la dernière version déposées. Les révisions nommées « Multiple » (notes, durées, déclarations) sont listées mais pas comptées : elles ne nomment pas une substance.
- **Santé Canada** : la colonne « Date Most Recently Published » de chaque ligne. Une ligne datée après la version précédente doit donner un changement.
- **EMA** : la colonne « Publication date » de chaque ligne. Une ligne marquée « (new) » ou « (update…) », ou datée après la version précédente, doit donner un changement. Une ligne nouvelle dont la fiche existait déjà (même CAS, même formule ou même synonyme) est un renommage relié : elle compte comme retrouvée.

## Clé de contrôle

`nitrosamines_key.jsonl` : limites relevées à la main dans les versions 2026-03-11 (Santé Canada) et 2026-09-24 (FDA), plus des paires « même molécule » et « molécules différentes ». Les cas difficiles ont été choisis exprès (nom écrit autrement, sigle partagé, noms proches, limite provisoire, valeur avec une note). La clé a été relevée par un agent neuf, à la demande du développeur. Il n'avait que les deux fichiers : ni le code ni la spec. En phase 3b, un second agent neuf a ajouté 22 limites relevées dans les quatre versions de l'EMA, 6 paires « même molécule » et 5 « différentes » (dont la pseudoéphédrine et l'éphédrine, et le sigle « NNB » donné à deux molécules), sans voir le code ni le registre produit.
