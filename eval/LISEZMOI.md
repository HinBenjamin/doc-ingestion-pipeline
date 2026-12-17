# Questions d'évaluation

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

Validé par Claire Morel le 17/12/2026, sans modification. À montrer pendant la démo (tâche 15) : une recherche d'un terme absent du corpus, par exemple « sulfoxaflor » (0 page dans les 8 PDF), doit afficher « Aucun résultat » et rien d'autre.
