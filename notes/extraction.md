# Extraction : écarts constatés (tâche 13, 17/12/2026)

Corpus : 8 avis, 1 407 pages. Docling 2.159.1, OCR désactivé.

| Variante | Morceaux | Temps |
|---|---|---|
| baseline (pypdf) | 3 221 | 17 s |
| docling | 4 431 | environ 45 min au premier passage ; 54 s depuis le cache |

## Tableaux (3 vérifiés contre le PDF)

- `u46d-2-4-d.pdf` p. 3, limites de quantification : **exact**. Docling garde « 0,1 µg/L » ; pypdf perd le « µ » (« 0,1 g/l »).
- `sdhi-vtr.pdf` p. 85, tableau 2 (ventes en kg) : **exact** (boscalid 2020 = 75 392).
- `indicateurs-risque-residus-2014.pdf` p. 40, annexe 1 : **défaut**. Deux lignes fusionnées en une : « Dichloropropane-1,2 Dichloropropane-1,3 » / « 0,014 non fixée ». La valeur est trouvée, mais on ne voit plus à quelle substance elle se rapporte. Le PDF fait foi : la page est citée.

## Conclusions (2 vérifiées contre le PDF)

- `neonicotinoides.pdf` p. 17 et `chlordecone-vtr-aliments.pdf` p. 19 : **texte identique**, sauf l'apostrophe typographique « ’ » rendue en « ' ».
- Les 8 fiches commencent à la section « Conclusions et recommandations de l'Agence/l'Anses ». Fin = prochain titre tout en majuscules, ou annexe / bibliographie / mots-clés.
- Limites :
  - la fin peut inclure la signature (« Dr Roger Genet ») ;
  - `varietes-tolerantes-herbicides.pdf` inclut les mots-clés anglais ;
  - `u46d-2-4-d.pdf` inclut les sections de classification jusqu'aux annexes ;
  - `sdhi-vtr.pdf` fait 17 131 caractères (plafond : 20 000).

## Écarts au plan

- Pas de `HybridChunker` : les éléments Docling sont regroupés page par page (`split_by_page`), donc un morceau ne franchit jamais une page. Pas de modèle de tokenisation à télécharger.
- OCR désactivé : les avis ont une couche texte, et le modèle d'OCR (RapidOCR) ne se charge plus sous `torch.load(weights_only=True)`. Forcer `weights_only=False` exécuterait du code venu du fichier de modèle.
- Docling met tous les titres au niveau 1 : la fin des conclusions suit la convention ANSES (grandes parties en majuscules), pas le niveau.
- Tableaux : les espaces et tirets d'alignement du Markdown sont compactés (texte des cellules inchangé). Un en-tête trop long est tronqué et marqué « […] ».

## Contrôle qualité (tâche 14)

Les deux variantes passent le contrôle : 0 erreur bloquante, aucune ligne de tableau mal alignée.

Les avertissements portent uniquement sur des pages sans morceau :
- pypdf : 10 pages, toutes blanches (pages 2 et 4, dernière page) ;
- Docling : 23 pages. Les pages en plus sont des pages de figures : en-tête de page seul (écarté par Docling) et parfois une légende, par exemple « Figure 7 : … » (surveillance-contaminants p. 103).

Écart connu : les légendes de figures ne sont pas cherchables dans la variante Docling. À reprendre si une question en dépend (parcourir les `PictureItem` et leurs légendes).

## Phase 2 : cache Docling

- Clé du cache : `<sha256 du PDF>-<empreinte>.json`, l'empreinte couvrant la version de Docling, l'OCR coupé et `TABLE_MODE`. Les fichiers `<sha256>.json` du pilote ne servent plus ; on peut les supprimer.
- Seule une conversion au statut `SUCCESS` est mise en cache ; l'écriture passe par un fichier temporaire.
- Hors ligne : `docling-tools models download layout tableformer -o data/models` (669 Mo), puis `DOCLING_ARTIFACTS_PATH=data/models HF_HUB_OFFLINE=1` ; le test lent `test_converts_offline_with_local_artifacts` passe.

## Phase 2 : mots coupés, en-têtes, abréviations

- Docling recolle un mot coupé en fin de ligne avec un trait d'union et une espace : « biochi- mique », « gastro- intestinaux ». Impossible de savoir sans dictionnaire si le trait d'union est une coupure de syllabe ou celui d'un mot composé ; le routeur indexe donc les deux formes recollées, sans toucher au texte.
- Les en-têtes et pieds de page courants sont rangés par Docling hors du corps (`furniture`) et ne sont pas dans le corpus. Un mot présent seulement dans l'en-tête (« Lutte contre Xylella fastidiosa ») ne rend pas la page trouvable. Choix gardé : sinon chaque page de l'avis répond au nom de l'avis.
- Les abréviations latines (« X. fastidiosa ») ne sont pas développées.
