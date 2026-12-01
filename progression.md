# Progression : Agent Culinaire

_Dernière mise à jour : 2026-12-01 (Étape 2)_

## État actuel
- Étape en cours : 3 (Recettes structurées), pas encore commencée
- Statut : Étape 2 validée. Pour que la bascule fonctionne, `GROQ_MODEL` doit valoir `qwen/qwen3.8-27b` dans `.env` (à faire par l'utilisateur).
- Le chat Streamlit fonctionne en français. Il appelle Gemini et bascule vers Groq en cas d'échec. L'historique est renvoyé au modèle, donc « remplace le beurre » modifie la recette en cours. Les sujets hors cuisine sont refusés poliment, et un message d'erreur clair s'affiche si les deux fournisseurs échouent. Les réponses sont encore en texte libre (Markdown).

## Étapes
- [x] Étape 1 : Fondations (validée le 2026-12-01)
- [x] Étape 2 : Chatbot minimal (validée le 2026-12-01)
- [ ] Étape 3 : Recettes structurées
- [ ] Étape 4 : Contraintes et substitutions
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

## Écarts par rapport à projet.md
- Ajout de `python-dotenv` dans les dépendances, absent de la stack.
- Le dépôt git a été initialisé à l'Étape 1.
- Ajout de `tests/test_llm.py` (tests de la bascule), absent de l'arborescence prévue.
- `llm.py` contient une option propre à Gemini (`reasoning_effort`). Elle reste confinée dans la table des fournisseurs, et le reste du code ignore toujours quel modèle répond.

## Résultats de vérification
- Tests pytest : 5/5 passent (`tests/test_llm.py` : Gemini répond, bascule après une erreur API, bascule si une clé manque, échec total, clé manquante).
- Script avec les vraies API (en surchargeant `GROQ_MODEL=qwen/qwen3.8-27b`) :
  - « Une recette de gâteau au chocolat » puis « remplace le beurre » : les 150 g de beurre sont remplacés par 100 ml d'huile, la recette complète est redonnée et le changement est signalé. Temps : 4 à 5 s par réponse.
  - Question hors cuisine (Coupe du monde 2022) : refus poli en 1,8 s.
  - Bascule réelle : Gemini a renvoyé une erreur 503 pendant les tests, et Groq a répondu. Avec un modèle Gemini invalide (bascule forcée), Groq répond en 1,9 s. Avec les deux modèles invalides, `LLMIndisponible` est levée.
- Application Streamlit testée dans un navigateur : le scénario recette puis « remplace le beurre » fonctionne, et le message rouge « service momentanément indisponible » s'affiche quand les deux fournisseurs échouent.
- Dernier rapport evaluer.py : pas encore disponible.

## Problèmes connus / dette
- Étape 5 : une détection par sous-chaîne crée des faux positifs (« lait » dans « laitue » ou « lait de coco », « noix » dans « noix de coco »). Prévoir une correspondance par mots entiers et sans doute une liste d'exclusions.
- Certains mots-clés sont volontairement larges (vin, vinaigre, fruits secs → sulfites ; vinaigrette, mayonnaise → moutarde) : mieux vaut un faux positif qu'un oubli.
- Gemini renvoie souvent l'erreur 503 (surcharge). Groq est donc souvent sollicité, avec un quota de 8 000 tokens par minute : une `RateLimitError` a été observée après plusieurs recettes enchaînées. Une conversation longue (historique entier renvoyé) atteindra ce quota plus vite.
- Gemini en texte libre : environ 6 s par recette, au-dessus de l'objectif de 5 s (à mesurer à l'Étape 6).
- `load_dotenv()` cherche `.env` à partir du dossier du script appelant. C'est sans effet pour `src/llm.py`, mais il faut y penser pour les scripts placés hors du projet.

## Prochaine action
- Commencer l'Étape 3 : écrire `src/schemas.py` (modèles pydantic `Ingredient`, `Recette`, `ListeRecettes` d'après le schéma de projet.md section 5), puis vérifier que `response_format` en JSON est accepté par `gemini-2.5-flash` et par `qwen/qwen3.8-27b` via les endpoints compatibles OpenAI.
