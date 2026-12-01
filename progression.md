# Progression : Agent Culinaire

_Dernière mise à jour : 2026-12-01 (Étape 1)_

## État actuel
- Étape en cours : 2 (Chatbot minimal), pas encore commencée
- Statut : Étape 1 validée
- Le projet s'installe dans un venv Python 3.13. L'arborescence est en place, avec des fichiers de code encore vides. `data/allergenes.json` contient les 14 allergènes et 388 mots-clés. `tests/jeu_de_test.json` contient 30 cas. Aucune fonctionnalité n'est encore codée.

## Étapes
- [x] Étape 1 : Fondations (validée le 2026-12-01)
- [ ] Étape 2 : Chatbot minimal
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

## Écarts par rapport à projet.md
- Ajout de `python-dotenv` dans les dépendances, absent de la stack.
- Le dépôt git a été initialisé à l'Étape 1.

## Résultats de vérification
- `pip install -r requirements.txt` : OK, `pip check` sans conflit. Versions installées : streamlit 1.67.0, openai 3.61.0, pydantic 2.14.4, python-dotenv 1.2.4, pytest 9.2.0.
- JSON validés par script : 14 allergènes, 30 cas (5 par nom, 10 par ingrédients, 10 avec contraintes, 5 avec allergie), identifiants uniques, références d'allergènes et de régimes valides, 3 à 8 ingrédients par liste.
- Dernier rapport evaluer.py : pas encore disponible.
- Tests pytest : aucun test pour l'instant.

## Problèmes connus / dette
- Étape 5 : une détection par sous-chaîne crée des faux positifs (« lait » dans « laitue » ou « lait de coco », « noix » dans « noix de coco »). Prévoir une correspondance par mots entiers et sans doute une liste d'exclusions.
- Certains mots-clés sont volontairement larges (vin, vinaigre, fruits secs → sulfites ; vinaigrette, mayonnaise → moutarde) : mieux vaut un faux positif qu'un oubli.
- Les noms de modèles de `.env.example` sont des exemples à vérifier dans AI Studio et la console Groq.

## Prochaine action
- Commencer l'Étape 2 : vérifier les noms de modèles Gemini Flash et Groq disponibles, créer `.env`, puis écrire `src/llm.py` (client `openai`, Gemini puis bascule vers Groq en cas d'erreur, de quota ou de délai dépassé).
