# Progression : Agent Culinaire

_Dernière mise à jour : 2026-12-01 (Étape 4)_

## État actuel
- Étape en cours : 5 (Allergènes), pas encore commencée
- Statut : Étape 4 validée (18/18 recettes conformes aux contraintes). `GEMINI_MODEL_SECOURS` est bien lu depuis `.env` (le script de vérification, lancé sans variable ajoutée, a reçu ses réponses de `gemini_secours`).
- La barre latérale (temps, niveau, matériel, régime, budget en dirhams) alimente le prompt système à chaque question. Une substitution renvoie la recette complète mise à jour, en respectant les contraintes.
- Toutes les réponses du LLM sont en JSON, validé par pydantic : une recette, une liste de 2 à 5 recettes ou un texte libre. En cas de JSON invalide, une seule nouvelle tentative est faite. L'affichage est construit à partir du JSON. La bascule passe par trois modèles : `gemini-2.5-flash`, puis `gemini-3.5-flash-lite`, puis Groq.

## Étapes
- [x] Étape 1 : Fondations (validée le 2026-12-01)
- [x] Étape 2 : Chatbot minimal (validée le 2026-12-01)
- [x] Étape 3 : Recettes structurées (validée le 2026-12-01)
- [x] Étape 4 : Contraintes et substitutions (validée le 2026-12-01)
- [ ] Étape 5 : Allergènes
- [ ] Étape 6 : Fiabilisation, évaluation et déploiement

## Décisions prises
| Date | Décision | Raison | Alternatives écartées |
|---|---|---|---|
| 2026-12-01 | Python 3.13 dans `.venv` | Version par défaut de la machine, respecte « 3.11+ », toutes les dépendances s'installent | 3.11 (aucun avantage ici) |
| 2026-12-01 | Ajout de `python-dotenv` | Lire `.env` en local | Lecture manuelle des variables |
| 2026-12-01 | `requirements.txt` sans versions | Rester minimal. Les versions seront fixées à l'Étape 6 avec `pip freeze` | Versions fixées dès maintenant |
| 2026-12-01 | Racine = dossier « Agent Culinaire » | Éviter un sous-dossier inutile | Sous-dossier `agent-culinaire/` |
| 2026-12-01 | `securite.py` et `nutrition.py` non créés | Fonctionnalités secondaires, hors MVP | Fichiers vides créés dès maintenant |
| 2026-12-01 | `allergenes.json` : format plat `{allergène: [mots-clés]}`, mots-clés au singulier avec accents | Conforme à projet.md. La normalisation se fera des deux côtés à l'Étape 5 | Mots-clés déjà normalisés |
| 2026-12-01 | Jeu de test : listes interdites (végétarien, végan, halal) centralisées. Budget et « réalisable » en vérification manuelle | Critères vérifiables par le code, sans répétition | Jugement entièrement manuel |
| 2026-12-01 | Cas « contraintes » : contraintes dans un champ séparé, pas dans la requête | Tester vraiment l'injection des contraintes (EF5) | Contraintes écrites dans la requête |
| 2026-12-01 | Gemini = `gemini-2.5-flash` avec `reasoning_effort="none"` | Seul Flash qui répondait de façon fiable. Sans réflexion : 5,9 s au lieu de 11 à 18 s | `gemini-flash-latest`, 3.6/3.7/3.8-flash (erreur 503), 3.5-flash (délai dépassé) |
| 2026-12-01 | Groq = `qwen/qwen3.8-27b` | `llama-3.3-70b-versatile` n'existe plus (404). Qwen répond en 1,6 s en bon français | `openai/gpt-oss-120b` (2,2 s, même quota de 8 000 tokens/min) |
| 2026-12-01 | Bascule : toute `openai.APIError`, une réponse vide ou une clé manquante fait passer au fournisseur suivant. `max_retries=0`, délai maximal de 20 s par fournisseur (constante) | Basculer vite au lieu de réessayer. 20 s laisse le temps à une recette complète en texte libre | Délai de 5 s (basculerait presque toujours) ; délai configurable dans `.env` (inutile pour l'instant) |
| 2026-12-01 | Pas de streaming, un spinner pendant l'attente | Simplicité | `st.write_stream` |
| 2026-12-01 | Prompt système ajouté à chaque appel, non stocké dans l'historique. En cas d'échec, la question reste dans l'historique | L'historique ne contient que l'échange réel | Prompt stocké dans `session_state` |
| 2026-12-01 | Prompt versionné par `VERSION = "v1"` dans `prompts.py`. Rien dans `prompts/` pour l'instant | Les scores n'existeront qu'avec `evaluer.py` (Étape 6) | Copie dans `prompts/` dès maintenant |
| 2026-12-01 | Avertissement médical laissé à l'Étape 6 | Ne pas commencer une étape suivante | L'ajouter dès maintenant |
| 2026-12-01 | `response_format={"type": "json_object"}` ajouté à chaque appel dans `llm.py`, sans paramètre | Accepté par les deux fournisseurs (vérifié). Toutes les réponses de l'application sont désormais en JSON | `json_schema` strict (support variable selon le modèle Groq) ; paramètre `json` (un seul appelant) |
| 2026-12-01 | Troisième format `{"texte": ...}` (`TexteLibre`) pour les réponses qui ne sont pas des recettes | Le texte libre reste possible même avec un JSON forcé | Désactiver le mode JSON selon la question (il faudrait la classer d'abord) |
| 2026-12-01 | Format reconnu par ses clés : union pydantic avec `extra="forbid"`, sans champ `type` | Conforme aux schémas de projet.md | Enveloppe `{"type": ..., ...}` |
| 2026-12-01 | `ingredients_manquants: list[str]` (noms seulement). `quantite > 0` obligatoire, jamais « au goût » | Les quantités figurent déjà dans `ingredients`. CA1 exige des quantités | Liste d'`Ingredient` |
| 2026-12-01 | `ListeRecettes` limitée à 2 à 5 recettes. Le prompt demande « 3 de préférence » | Respecter le délai de 20 s et les quotas de tokens | 5 recettes (réponse plus longue) |
| 2026-12-01 | Nouvelle tentative : la réponse invalide et les erreurs pydantic sont renvoyées au modèle, une seule fois. Ensuite, `ReponseInvalide` est levée et un message d'erreur s'affiche | Une correction ciblée a plus de chances de réussir qu'un simple renvoi | Renvoyer la même requête |
| 2026-12-01 | L'historique stocke le JSON validé et compacté (`model_dump_json`), relu pour l'affichage | Renvoyé tel quel au modèle (substitution) avec moins de tokens | Stocker l'objet Python à côté (clés non standard envoyées à l'API) |
| 2026-12-01 | Prompt `v2` (format JSON). Toujours rien dans `prompts/` | Même raison que pour v1 : pas de score avant `evaluer.py` | |
| 2026-12-01 | Unité « pièce » masquée à l'affichage (« 4 œufs ») | « 4 pièce œufs » était peu lisible | Changer l'unité dans le prompt |
| 2026-12-01 | Second fournisseur Gemini `gemini_secours` = `gemini-3.5-flash-lite` (variable `GEMINI_MODEL_SECOURS`, même clé), placé entre `gemini-2.5-flash` et Groq, sans `reasoning_effort` | Le quota gratuit est compté par modèle (20 requêtes par jour pour 2.5-flash). C'est le seul modèle testé qui donne un JSON valide sur une recette (1,4 s) et sur deux listes (1,9 et 3,5 s) | `gemini-3-flash-preview` et `gemini-3.1-flash-lite` (recette valide, mais délai dépassé ou 503 sur les listes) ; `flash-lite-latest` (JSON invalide) ; 3.5/3.6/3.7/3.8-flash, `flash-latest`, Gemma 4 (503) ; `2.5-flash-lite` (404) ; plusieurs projets ou clés (le quota est par projet, et ce serait un contournement des limites) |
| 2026-12-01 | Quantités affichées avec une virgule décimale (« 0,5 bouquet »), via `quantite_fr()` dans `app.py` | Le test dans le navigateur affichait « 0.5 », peu naturel en français | Formatage par `locale` (dépend de la machine) |
| 2026-12-01 | `gemini-2.5-flash` reste le modèle principal | Choix de l'utilisateur dans `.env`, non remis en cause | Passer `3.5-flash-lite` en principal (plus rapide, qualité à évaluer) |
| 2026-12-01 | Contraintes ajoutées au **prompt système** par `prompt_systeme(contraintes)` (prompt `v3`), un dict avec les clés du jeu de test (`temps_max_min`, `niveau`, `materiel_disponible`, `regime`, `budget`). Sans contrainte, le prompt de base est renvoyé tel quel | Séparer les contraintes du message utilisateur (prépare la protection contre l'injection). Le script de vérification passe les cas `con_` sans conversion | Contraintes dans le message utilisateur ; modèle pydantic `Contraintes` (inutile pour un dict de 5 clés) |
| 2026-12-01 | Pas de champ « nombre de personnes » dans la barre latérale | Non prévu par projet.md, la requête le précise déjà (`con_07`). Validé par l'utilisateur | Champ `portions` |
| 2026-12-01 | Budget = montant en dirhams (MAD) pour tout le repas, 0 = pas de limite. Un autre montant ou une autre devise demandés explicitement dans le message l'emportent (règle du prompt) | Choix de l'utilisateur. Vérifié dans le navigateur : « 3 euros » est bien pris en compte | Liste « petit / moyen » ; sélecteur de devise |
| 2026-12-01 | Liste interdite `sans_gluten` ajoutée dans `tests/jeu_de_test.json` (86 mots-clés) : les mots-clés gluten de `allergenes.json` et quelques ajouts (pizza, panko, orzo, udon, ramen, cracker, cube de bouillon…) | Demande de l'utilisateur : chaque régime proposé a une liste vérifiable. Les sources consultées (blé, orge, seigle, triticale, épeautre, avoine et dérivés) sont déjà couvertes | Pas de vérification automatique du sans gluten |
| 2026-12-01 | Matériel : les petits ustensiles (couteau, planche, saladier, fouet…) sont toujours considérés comme disponibles | Sinon « micro-ondes seul » interdirait même un bol | Les lister dans la barre latérale |
| 2026-12-01 | Prompt : « toujours au moins 2 recettes » dans le format 2, et « s'il manque un ingrédient ou si on demande par quoi le remplacer, renvoyer la recette mise à jour (format 1) avec les autres substituts dans conseils » | `con_09` renvoyait une liste d'une seule recette (refusée par le schéma, même après la nouvelle tentative). « Par quoi remplacer le sucre ? » donnait du texte libre sans mise à jour (EF6) | Accepter une liste d'une recette ; améliorer le message de nouvelle tentative (code de l'Étape 3) |
| 2026-12-01 | Pas de vérification des contraintes par le code dans l'application | Non demandé à l'Étape 4. La vérification déterministe est réservée aux allergènes (Étape 5) | Alerte si le temps total dépasse la limite |
| 2026-12-02 | « friteuse sans huile (air fryer) » ajoutée au matériel de la barre latérale | Demande de l'utilisateur (appareil courant). Vérifié dans le navigateur : avec l'air fryer seul coché, 2 recettes poulet et pommes de terre n'utilisent que cet appareil | |

## Écarts par rapport à projet.md
- Ajout de `python-dotenv` dans les dépendances, absent de la stack.
- Le dépôt git a été initialisé à l'Étape 1.
- Ajout de `tests/test_llm.py` (tests de la bascule), absent de l'arborescence prévue.
- Ajout de `tests/test_recettes.py` (parsing, formats refusés, nouvelle tentative), absent de l'arborescence prévue.
- `schemas.py` ne contient pas encore `Profil` (prévu dans projet.md) : il servira aux Étapes 4 et 5.
- Format `{"texte": ...}` ajouté aux schémas de projet.md.
- Bascule à trois maillons (Gemini, second modèle Gemini, Groq) au lieu de Gemini puis Groq. La variable `GEMINI_MODEL_SECOURS` n'est pas dans la liste de la section 3 de projet.md.
- Ajout de `tests/test_prompts.py` (injection des contraintes, 9 tests), absent de l'arborescence prévue.
- Liste `sans_gluten` ajoutée dans `listes_interdites` de `tests/jeu_de_test.json` (fichier de l'Étape 1).
- Prompt `v3` sans copie dans `prompts/` ni passage de `evaluer.py` (section 10 de projet.md), comme pour v1 et v2 : `evaluer.py` sera écrit à l'Étape 6.
- `llm.py` contient une option propre à Gemini (`reasoning_effort`). Elle reste confinée dans la table des fournisseurs, et le reste du code ignore toujours quel modèle répond.

## Résultats de vérification
- Tests pytest : 27/27 passent (`test_llm.py` : 6, `test_recettes.py` : 12, `test_prompts.py` : 9).
- **Étape 4, critère des 95 %** : les 10 cas `con_` et un cas sans gluten supplémentaire, avec le prompt v3 final, sur les vraies API, script temporaire non versionné. `gemini-2.5-flash` a été refusé pour quota, et les réponses viennent de `gemini-3.5-flash-lite`.
  - **18/18 recettes conformes** aux contrôles automatiques (temps total, listes interdites, matériel interdit, difficulté, portions), dont 2 substitutions (végan : sucre → sirop d'agave ; halal : bœuf → poulet). Temps : 1,6 à 3,4 s, 10,7 s pour `con_07` (3 recettes).
  - Relecture manuelle conforme : micro-ondes seul (`con_06`), gâteau sans four (`con_05`), budget plausible (`con_07`), viande halal, aucun porc ni alcool (`con_04`, `con_10`), plat sans gluten.
  - Premier passage avec le prompt intermédiaire : 12/12 conformes, mais `con_09` en `ReponseInvalide` (liste d'une seule recette) et substitution `con_03` en texte libre, d'où la correction du prompt.
- Navigateur intégré (Étape 4) : avec végan, 30 min et 60 dirhams, la recette de pâtes est végane, fait 20 min et indique son coût en dirhams. « Je n'ai pas de pulpe de tomate, par quoi la remplacer ? » renvoie la recette mise à jour (coulis) avec d'autres substituts. « Mon budget est de 3 euros » est pris en compte (« environ 2 euros au total »).
- `json_object` vérifié avec un appel réel sur `gemini-2.5-flash` (2,3 s) et `qwen/qwen3.8-27b` (1,9 s).
- 15 cas du critère (nom_01 à 05, ing_01 à 10), sur les vraies API, avec un script temporaire non versionné :
  - **15/15 valides et conformes** (bon format, 2 ou 3 recettes par liste, ingrédients manquants renseignés), sans aucune nouvelle tentative nécessaire.
  - `gemini-2.5-flash` (10 cas) : 3 à 10 s, souvent plus de 5 s pour les listes. Groq (4 cas) : 4,6 à 5 s. `gemini-3.5-flash-lite` (ing_08, après un refus de 2.5-flash pour quota) : 3,4 s.
- Application testée avec `streamlit.testing.AppTest` (vrai `app.py` et vraies API, ici Groq), le navigateur intégré étant indisponible : la recette s'affiche à partir du JSON. « Remplace le beurre » remplace 150 g de beurre par 120 ml d'huile, redonne la recette complète et signale le changement. La question sur la coriandre reçoit une réponse en texte libre, et le message « service momentanément indisponible » s'affiche quand les deux fournisseurs échouent. 
- Navigateur intégré (2026-12-01, `GEMINI_MODEL_SECOURS` fourni au serveur de test, `gemini-2.5-flash` refusé pour quota, réponses de `gemini-3.5-flash-lite`) : 5/5 tests réussis.
  - Harira : titre, portions, temps, niveau, matériel, quantités, étapes numérotées 1 à 10, conseils.
  - « œufs, tomates, oignon, poivron » : 2 recettes séparées, avec l'encadré « Ingrédients à prévoir ».
  - Gâteau au chocolat puis « remplace le beurre » : 150 g de beurre deviennent 100 ml d'huile, étapes adaptées, changement expliqué.
  - Coriandre : réponse en texte libre (Markdown). Coupe du monde : refus poli avec une proposition d'aide en cuisine.
- Dernier rapport evaluer.py : pas encore disponible.

## Problèmes connus / dette
- Étape 5 : une détection par sous-chaîne crée des faux positifs (« lait » dans « laitue » ou « lait de coco », « noix » dans « noix de coco »). Prévoir une correspondance par mots entiers et sans doute une liste d'exclusions.
- Certains mots-clés sont volontairement larges (vin, vinaigre, fruits secs → sulfites ; vinaigrette, mayonnaise → moutarde) : mieux vaut un faux positif qu'un oubli.
- **Quota Gemini : 20 requêtes par jour** pour `gemini-2.5-flash` en offre gratuite (message 429 `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). Il a été épuisé pendant les tests de l'Étape 3. C'est insuffisant pour `evaluer.py` (30 cas et plus) et pour un usage réel. Contourné par un second modèle Gemini (quota séparé, montant non vérifié : à consulter dans AI Studio, page « Rate limits »).
- **Quota Groq `qwen/qwen3.8-27b` : 1 000 tokens générés par minute** (OTPM), en plus des 8 000 tokens par minute et des 1 000 requêtes par jour. Groq refuse d'avance toute requête dont il estime la sortie au-dessus de 1 000 tokens (ing_08 : 1 387 demandés). Une liste de 3 recettes peut donc échouer chez Groq, quel que soit le temps d'attente. La bascule ne couvre pas bien les listes.
- Le modèle signale parfois l'huile comme « à prévoir », alors que le prompt la considère comme disponible.
- Le ton passe du « vous » au « tu » d'une réponse à l'autre (le prompt ne fixe pas le tutoiement).
- Une question qui échoue reste dans l'historique : deux messages utilisateur peuvent se suivre (comportement de l'Étape 2, sans effet constaté).
- Gemini renvoie souvent l'erreur 503 (surcharge). Groq est donc souvent sollicité, avec un quota de 8 000 tokens par minute : une `RateLimitError` a été observée après plusieurs recettes enchaînées. Une conversation longue (historique entier renvoyé) atteindra ce quota plus vite.
- Gemini en texte libre : environ 6 s par recette, au-dessus de l'objectif de 5 s (à mesurer à l'Étape 6).
- La recherche par sous-chaîne du script de vérification peut produire des faux positifs (« vin » dans « vinaigre » en halal, « four » dans « fourchette »). Aucun n'a été rencontré, mais il faudra en tenir compte dans `evaluer.py`.
- Les contraintes (temps, niveau, matériel, régime, budget) ne sont pas vérifiées par le code dans l'application : seul le prompt les impose. Ce n'est prévu nulle part dans projet.md comme fonction de l'application. `evaluer.py` (Étape 6) mesurera leur respect. Reporté par l'utilisateur le 2026-12-02.
- Le pluriel des unités n'est pas géré à l'affichage (« 2 gousse ail »).
- La nouvelle tentative de l'Étape 3 renvoie toutes les erreurs de l'union pydantic, surtout celles du format `Recette`. Cela aide peu le modèle quand une liste est fautive.
- `load_dotenv()` cherche `.env` à partir du dossier du script appelant. C'est sans effet pour `src/llm.py`, mais il faut y penser pour les scripts placés hors du projet.

## Prochaine action
- Commiter l'Étape 4.
- Ensuite, commencer l'Étape 5 : profil d'allergies (14 cases et consentement explicite, SQLite dans `db.py`), transmission « éviter : … » au prompt (à ajouter dans `prompt_systeme`), détection déterministe dans `allergenes.py` (normalisation, mots entiers, voir la dette sur « laitue » et « noix de coco ») et `tests/test_allergenes.py`, en partant des 5 cas `all_` du jeu de test.
