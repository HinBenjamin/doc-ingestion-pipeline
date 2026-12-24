# Résultats du pilote (17/12/2026)

> **Scénario fictif.** Le client (« Institut Agro-Santé ») et Claire Morel sont inventés : son rôle a été joué par une IA (Claude), pour un exercice. Les questions n'ont donc été validées par aucun expert du domaine. Les avis de l'Anses et les listes des agences sont réels, et les mesures ont bien été faites dessus.

Corpus : 8 avis ANSES, 1 407 pages. 21 questions (20 validées par Claire Morel (personnage fictif), 1 ajoutée après la revue finale) (`eval/questions.jsonl`). Mesure : `rag_fast/evals/retrieval_eval.py`, sortie brute dans `reports/eval-pilot.json`.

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

## Phase 2 — signalement « Tableau à vérifier sur le PDF »

Règles réglées sur les 5 tableaux « réglage » seulement, puis contrôlées une fois sur les 10 « notation » (`src/ingest/quality.py`, `table_suspect`) :

1. une ligne dont la première cellule a avalé les valeurs (≥ 2 nombres) et dont le reste est surtout vide ;
2. une colonne de nombres seuls où une cellule contient deux nombres collés ;
3. la colonne des noms passée à la fin (en-tête « Substance | 2008 … 2020 », lignes « nombres … | nom »).

| Mode | Tableaux faux | Faux non signalés | Justes signalés à tort |
|---|---:|---:|---:|
| **accurate (production)** | 1 | **0** | **0** |
| fast (pour info) | 4 | 2 (Indicateurs p. 40, valproate p. 12, tous deux « notation ») | 0 |

Réglage : la première version (« ligne à moitié vide », « cellule à plusieurs nombres ») signalait à tort 2 tableaux justes sur 5 (une ligne de nourrissons presque vide par nature ; des cellules « 25 IC95 : 19,1-35,1 »). Les règles 1 et 2 ont été resserrées, la règle 3 ajoutée après l'erreur fast du tableau SDHI p. 85 (groupe réglage).

Limite : 15 tableaux, c'est peu. Les erreurs fast montrent des formes que les règles ne voient pas (colonnes décalées d'un cran). Docling signale aussi dans son journal des cellules qu'il « laisse tomber » (`MatchingPostProcessor`) ; ce signal n'est pas encore relié au tableau concerné.

## Phase 2 — mesures finales (19/12/2026)

Corpus : les 39 avis du dossier partagé, mode accurate, règles de signalement réglées (release `20261219-110659`, 14 626 passages, 0 PDF écarté). Questions : `eval/questions.jsonl`, 30 questions (24 du pilote et de l'étape 1, 3 pièges écrits par un agent qui n'a lu ni le code ni le plan, 3 RBAC). Mesure : `evals/retrieval_eval.py` du routeur et `eval/tables_eval.py`.

| Cible (conception §5.6) | Résultat | |
|---|---|---|
| Exhaustivité mots-clés | 100 % (11 questions) | atteinte |
| Précision mots-clés | 100 % | atteinte |
| Fuites RBAC | 0/3 | atteinte |
| Tableaux faux non signalés (groupe « notation ») | 0 ; cellules exactes 41/43, seul faux : Indicateurs p. 40, signalé | atteinte |
| Groupe « réglage », pour info | 24/24, 0 faux | |

Mise à jour nocturne depuis le cache (rien de nouveau) : **1 min 33 s** pour 39 avis. Première conversion complète en accurate : 21:09 → 11:05, environ 14 h, mais le CPU était partagé une bonne partie du temps avec l'essai Docker de bout en bout ; à remesurer sur le serveur.

Signalements : 211 passages « Tableau à vérifier sur le PDF », dans 16 avis sur 39.

Ce que la mesure à blanc sur le corpus fast a trouvé (exhaustivité 90,6 % avant correction) :

1. **Mots coupés en fin de ligne** (`prostatectomie`, piège 1) : dans les cellules de tableau, Docling rend « prostatecto- mie » (environ 390 cas en cellules, 104 en texte, sur les 39 avis). Corrigé dans le routeur : l'index ajoute « prostatectomie » et « prostatecto-mie » pour chaque « x- y », et l'extrait surligne le mot coupé. Le texte affiché ne change pas.
2. **Erreurs de la clé** : `Toxocara canis` p. 15 (« canis » n'y est que dans « mécanismes » ; ma recherche de pages cherchait des sous-chaînes) ; `Xylella Corse` p. 30, 34, 35, 41 (« Xylella » n'y est que dans l'en-tête courant, que Docling retire ; le corps écrit « X. fastidiosa »). Pages retirées de la clé. Limite expliquée dans le guide de la veille : chercher aussi la forme abrégée (`fastidiosa Corse` retrouve p. 30 et 41).

Recherche classée (Recall@5, chemin des questions en langage naturel, coupé en production faute de clé de modèle) : accurate 81,2 %, fast 87,5 %. Écart : `tableau-02` (DJA du dichloropropane-1,2) porte sur le tableau Indicateurs p. 40 ; en fast, Docling ne le voyait pas comme un tableau et le texte se classait 1er ; en accurate, c'est un gros passage aux lignes fusionnées, signalé, qui sort du top 30. La recherche par mots-clés, elle, le trouve. Pas une cible de la phase 2 ; à revoir si le chemin LLM est rouvert.

## Phase 3a : registre nitrosamines (20/12/2026)

Listes déposées (provenance dans `eval/LISEZMOI.md`) : Santé Canada 2024-12-11 et 2026-03-11 ; FDA 2025-08-18, 2026-03-19, 2026-08-06 et 2026-09-24. Clé de contrôle : 59 limites, 12 paires « même molécule », 6 paires « différentes », relevées par un agent neuf qui n'avait que les deux listes à jour.

```bash
uv run python eval/nitrosamines_eval.py --inbox data/inbox --key eval/nitrosamines_key.jsonl
```

| Critère (spec § 6.4) | Cible | Sans alias | Avec 3 lignes dans `nitrosamines.csv` |
|---|---|---|---|
| Changements annoncés retrouvés (révisions FDA, dates des lignes Santé Canada) | 100 % | 41/41 | 41/41 |
| Changement signalé à tort | 0 | 2 lignes à relire, un renommage (voir plus bas) | idem |
| Chiffre faux sans « à vérifier » | 0 | 0 (59/59 justes) | 0 |
| Nitrosamines différentes fusionnées | 0 | 0/6 | 0/6 |
| Même nitrosamine reconnue d'une liste à l'autre | ≥ 90 % | 9/12 (75 %) : **manqué** | 12/12 |

Les 3 paires restées à part ne peuvent être réunies que par le fichier d'alias, puisque le registre ne rapproche jamais par ressemblance :
- un synonyme : N-nitroso-salbutamol (Santé Canada) et N-nitroso-albuterol (FDA) ;
- une autre nomenclature : N-nitroso-4-(methylamino)butyric acid et N-nitroso-N-methyl-4-aminobutyric acid (même sigle NMBA, mais un sigle ne relie jamais deux lignes) ;
- un « N- » en plus : N-nitroso-N-desmethyl-diphenhydramine et N-nitroso-desmethyl-diphenhydramine.

Lignes proposées à l'équipe réglementaire pour `nitrosamines.csv`, à valider par elle : les trois paires ci-dessus, plus `N-nitroso-apixaban Impurity B,,N-nitroso-apixaban EP Impurity B`. Cette dernière ligne fait disparaître les 2 changements sans annonce : Santé Canada a renommé cette impureté entre 2024 et 2026 (pas de CAS, même limite), et le registre l'affiche comme « retirée » puis « ajoutée ».

Sur les dernières versions : 394 substances, dont 81 dans les deux listes et 8 en désaccord (la catégorie 1 vaut 18 ng/jour chez Santé Canada et 26,5 à la FDA). 15 lignes de Santé Canada n'ont pas de chiffre, seulement « ** » (traiter comme impureté non mutagène) : elles sont « à vérifier sur la source ». Changements trouvés sur toutes les versions : 27 ajouts, 10 valeurs, 2 précisions, 2 substances d'origine, 1 retrait.

Ce que les vraies listes ont appris (tout est corrigé et testé) :
1. **Santé Canada** : en-têtes avec majuscules, retours à la ligne et notes ; la ligne d'en-tête est la 21e ; « ― » et « _ » veulent dire « sans objet » ; « ^ » est une note.
2. **FDA** : le tableau 2 donne l'unité dans l'en-tête, pas dans la cellule.
3. **Même limite inscrite pour un autre médicament** (dorzolamide + timolol à la FDA, quétiapine chez Santé Canada) : invisible au départ. C'est maintenant un changement « substance d'origine changée ».
4. **CAS corrigé** par Santé Canada (269760-88-8 → 296760-88-8) : affiché comme un retrait suivi d'un ajout. Un nom vu avec deux CAS est maintenant rangé sous son nom.
5. **Cellules FDA à deux noms** (« … aka … », « … or … ») : découpées. Chaque nom relie la ligne, et la recherche le trouve.
6. **Révisions FDA « Multiple »** (notes, durées, déclaration) : elles ne nomment pas de substance. Listées par la mesure, pas comptées.

Pas fait : la démonstration (5 nitrosamines en moins d'une minute chacune) avec l'équipe, et le contrôle sans réseau sur l'image Docker reconstruite.

## Phase 3b : liste de l'EMA (20/12/2026)

Listes ajoutées (provenance dans `eval/LISEZMOI.md`) : EMA 2025-05-15 (Rév. 9), 2025-12-01 (Rév. 11), 2026-06-01 (Rév. 13) et 2026-10-01 (Rév. 14), en plus des listes de la phase 3a. Clé de contrôle : 22 limites EMA, 6 paires « même molécule » et 5 « différentes » de plus. Elles ont été relevées par un agent neuf, qui n'a vu que les fichiers.

| Critère (spec § 6.4) | Cible | Sans alias | Avec 4 lignes dans `nitrosamines.csv` |
|---|---|---|---|
| Changements annoncés retrouvés (+ lignes EMA marquées « new »/« update » ou datées entre deux versions) | 100 % | 109/109 | 109/109 |
| Changement signalé à tort | 0 | 44 lignes à relire, dont 18 avec « peut-être un renommage » | 42, dont 16 |
| Chiffre faux sans « à vérifier » | 0 | 0 | 0 |
| Nitrosamines différentes fusionnées | 0 | 0/11 | 0/11 |
| Même nitrosamine reconnue d'une liste à l'autre | ≥ 90 % | 15/18 (83 %) : **manqué** | 18/18 |

Les 3 paires restées à part :
- N-nitroso-salbutamol et N-nitroso-albuterol ;
- N-nitroso-N-desmethyl-diphenhydramine et N-nitroso-desmethyl-diphenhydramine (déjà en phase 3a) ;
- N-nitroso-benzathine (EMA) et N-nitroso-N,N'-dibenzylethanediamine (Santé Canada) : la benzathine *est* la N,N'-dibenzyléthylènediamine, mais aucun CAS, aucune formule ni aucun synonyme publié ne le dit.

Lignes proposées à l'équipe réglementaire pour `nitrosamines.csv` (à valider par elle) : ces trois paires, plus celle de l'apixaban de la phase 3a.

Les 42 changements sans annonce sont de vrais changements de la liste, que l'EMA ne marque pas :
- 9 précisions reformulées (par exemple « CPDB ou LCD » devenu « LCDB ») ;
- 4 substances d'origine corrigées (« Ritanovir » → « Ritonavir ») ;
- 5 limites changées sur une ligne restée datée de 2023 (paroxétine 1300 → 1500, acide folique 1500 → NMI, méglumine 1500 → 100, vancomycine 1500 → NMI, benzydamine 400 → 1500) ;
- 24 retraits et ajouts, surtout les renommages d'octobre 2026.

Pour 8 de ces renommages, le registre écrit sur les deux lignes « peut-être renommée en … (même médicament d'origine, même limite) : vérifier ». Les autres se lisent un par un.

Sur la dernière version de l'EMA : 274 lignes (272 cases, dont 2 à deux noms), 19 « NMI » (non mutagène : contrôlée selon ICH Q3A/B) et 1 case vide (« à vérifier »). 143 substances de l'EMA sont aussi dans la liste de Santé Canada ou de la FDA, et 74 dans les trois. Changements EMA trouvés sur toutes les versions : 68 ajouts, 13 retraits, 11 valeurs, 14 précisions, 4 substances d'origine.

Ce que les vraies listes ont appris (tout est corrigé et testé) :
1. **L'annexe est un fichier Excel** (l'ancienne adresse du PDF y redirige) : deux onglets, la ligne d'en-tête change d'un onglet et d'une révision à l'autre, et la date de version est dans le fichier.
2. **Une case à deux noms** (« N-nitroso-pseudoephedrine / N-nitrosoephedrine ») a un seul CAS pour deux molécules. Donné aux deux noms, il les fusionnait, avec leurs lignes FDA. Le CAS et la formule d'une telle case ne sont plus donnés à aucun des deux.
3. **Un synonyme publié peut désigner une autre ligne** : l'EMA (Rév. 13) donne « N-nitrosoephedrine » comme synonyme de la pseudoéphédrine, alors que la FDA en fait deux lignes. Deux noms qu'une liste publie sur deux lignes ne sont jamais réunis ; le registre l'écrit dans ses avertissements. Deux noms d'une même case peuvent rester une seule molécule (« aryl piperazine / desalkylquetiapine »).
4. **Les marques de date** (« (new) », « (update) », « (note updated) ») ne valent que pour la révision qui les porte.
