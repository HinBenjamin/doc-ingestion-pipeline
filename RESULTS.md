# Résultats du pilote (17/12/2026)

Corpus : 8 avis ANSES, 1 407 pages. 20 questions validées par Claire Morel (`eval/questions.jsonl`). Mesure : `rag_fast/evals/retrieval_eval.py`, sortie brute dans `reports/eval-pilot.json`.

| Corpus | Recall@5 | MRR | Texte (7) | Tableau (5) | Exhaustivité mots-clés (5) | Précision mots-clés | Fuites d'accès (3) |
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
