# Résultats du pilote (17/12/2026)

Corpus : 8 avis ANSES, 1 407 pages. 21 questions (20 validées par Claire Morel, 1 ajoutée après la revue finale) (`eval/questions.jsonl`). Mesure : `rag_fast/evals/retrieval_eval.py`, sortie brute dans `reports/eval-pilot.json`.

| Corpus | Recall@5 | MRR | Texte (7) | Tableau (5) | Exhaustivité mots-clés (6) | Précision mots-clés | Fuites d'accès (3) |
|---|---:|---:|---:|---:|---:|---:|---:|
| avant (pypdf) | 91,7 % | 0,739 | 100 % | 80 % | **100 %** | 100 % | **0** |
| après (Docling) | 83,3 % | 0,736 | 85,7 % | 80 % | **100 %** | 100 % | **0** |

Temps d'une recherche exacte sur `/recherche` (4 431 morceaux, en mémoire) : 5 à 16 ms.

## Lecture

- **Le besoin principal est couvert.** La recherche par mots-clés exacte trouve toutes les pages attendues, sans faux résultat, dans les deux variantes. Aucun document n'a été montré à un profil qui n'y a pas droit.
- **Le classement par pertinence est le point faible**, et il ne sert qu'aux questions en langage naturel (`/v1/query`). Les deux questions ratées ont leur réponse dans le corpus, à la bonne page, mais au-delà du 5ᵉ rang : les pages du rapport SDHI se ressemblent beaucoup.
- **Biais de mesure :** les pages attendues ont été relevées avec pypdf. Cela avantage la variante « avant » sur les questions de texte.

## Trois exemples

1. **Gain de Docling.** Limite de quantification du 2,4-D dans l'eau (`u46d-2-4-d.pdf` p. 3) : Docling garde « 0,1 µg/L » dans un tableau lisible ; pypdf donne « 0,1 g/l ». Le « µ » est perdu, donc la valeur est fausse d'un facteur un million. Seul Docling produit aussi les fiches « Conclusions et recommandations de l'Agence » (8 fiches sur 8, recopiées mot pour mot).
2. **Échec.** « Quelle DJA le groupe de travail retient-il pour le benzovindiflupyr ? » (`sdhi-vtr.pdf` p. 112) : les deux variantes classent d'abord la p. 111 (même substance, autre valeur). Autre défaut, côté Docling : dans l'annexe 1 des indicateurs (p. 40), deux lignes du tableau sont fusionnées (« Dichloropropane-1,2 Dichloropropane-1,3 / 0,014 non fixée »).
3. **NotebookLM : non mesuré.** La comparaison demande un compte Google et un passage manuel des 20 questions (avis publics uniquement). Elle reste à faire par le développeur.

## Conséquences pour la phase 2

- **Pas de Qdrant pour l'instant.** La recherche exacte est complète, et 16 ms au pire sur 4 431 morceaux. Une base vectorielle ne corrige pas un mauvais classement entre deux pages presque identiques. À rouvrir au-delà d'environ 100 000 morceaux, ou si des questions en langage naturel sans mot exact deviennent le besoin principal.
- **À faire :**
  1. reclasser les résultats du chemin LLM (bonus pour le titre de section, ou un modèle de reclassement local) ;
  2. reprendre les légendes de figures dans la variante Docling ;
  3. alimenter le pipeline depuis le stockage interne de l'institut (avis récents, notes internes) plutôt que depuis le web.
- **Variante retenue : Docling**, pour les unités exactes, les tableaux lisibles et les fiches. Le premier passage coûte environ 45 minutes sur ce corpus, puis moins d'une minute depuis le cache.

## Revue finale (18/12/2026)

Les chiffres ci-dessus tiennent compte des corrections suivantes.

Un relecteur neuf a trouvé deux défauts de la recherche exacte, invisibles avec les 20 questions d'origine :

1. **Faux résultats.** Le titre du passage (avis + section) comptait comme du texte. Exemple : « SDHI » renvoyait 1 309 passages, dont 995 sans le mot.
2. **Pages manquées.** Le « ET » était vérifié par passage, pas par page. Exemple : « boscalid ARfD » manquait 3 pages sur 10 dans le rapport SDHI.

Corrections (rag_fast, `match_all`) :
- la recherche exacte ne regarde que le texte ;
- tous les termes doivent figurer sur la même **page**, en ne comptant que les passages visibles par le profil.

Une question piège a été ajoutée : `motcle-06` « perfectible », un mot présent dans des titres de section. Avec l'ancien code, la précision tombait à 86,7 % ; elle est maintenant de 100 %. Après correction, « SDHI » renvoie 314 passages, tous contenant le mot, et « boscalid ARfD » trouve les 10 pages.

Leçon pour la phase 2 : un jeu de test écrit par la personne qui construit l'outil rate ses angles morts. Il faut des questions choisies pour casser l'outil.

## Phase 2 — tableaux : fast ou accurate (18/12/2026)

Jeu de contrôle : 15 tableaux de 8 avis, 67 cellules lues à la main sur le rendu des pages (`eval/tables.jsonl` ; 5 « réglage », 10 « notation »). Mesure : `eval/table_modes.py`, qui convertit seulement ces pages avec le même convertisseur que le pipeline. En fast, elle redonne exactement le résultat du passage complet (53/67, mêmes tableaux faux) : la méthode tient.

| Mode | Cellules exactes | Tableaux faux | Faux non signalés |
|---|---:|---|---|
| fast | 53/67 (79,1 %) | 4 : SDHI p. 85 (colonne des substances passée à la fin), Indicateurs p. 40 (grand tableau abandonné, texte en une cellule), SDHI p. 112 (cellules fusionnées), valproate p. 12 (colonnes décalées) | 3 |
| **accurate** | **65/67 (97,0 %)** | 1 : Indicateurs p. 40 | **0** |

Choix : **accurate** (défaut du code et de l'image). Coût : la première conversion complète est refaite une fois ; les nuits suivantes ne convertissent que les PDF nouveaux ou modifiés (cache).

Piège de mesure : dans un même processus, Docling garde le premier modèle de tableaux chargé ; une comparaison fast/accurate dans un seul processus mesure deux fois fast. D'où un processus par mode.
