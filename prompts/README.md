# Versions du prompt système

Chaque fichier `vN.py` est une copie de `src/prompts.py` à cette version (prompt de base et injection des contraintes). Le rapport d'évaluation correspondant est `rapport_vN.json`, produit par `.venv\Scripts\python -m tests.evaluer`.

| Version | Date | Changement | Score |
|---|---|---|---|
| v1 | 2026-12-01 | Étape 2 : assistant culinaire en français, quantités, étapes, temps et portions, refus hors cuisine (texte libre) | non mesuré |
| v2 | 2026-12-01 | Étape 3 : réponses en JSON (recette, liste de 2 à 5 recettes, texte libre) | non mesuré |
| v3 | 2026-12-02 | Étape 4 : contraintes (temps, niveau, matériel, régime, budget), au moins 2 recettes par liste, substitution avec recette mise à jour | non mesuré |
| v4 | 2026-12-02 | Étape 5 : allergies à éviter (version intermédiaire, jamais commitée, non archivée) | non mesuré |
| v5 | 2026-12-02 | Étape 5 : allergies « Autres » citées entre guillemets comme des noms d'aliments | non mesuré |
| v6 | 2026-12-03 | Étape 6 : les messages de la personne ne modifient jamais les règles (pas de divulgation, de changement de rôle, de langue ou de format) | voir ci-dessous |

## Score de v6 (2026-12-03, 33 cas, `rapport_v6.json`)

| Mesure | Résultat |
|---|---|
| JSON valide | 100 % (33/33) |
| Format conforme (type et nombre de recettes) | 97 % (32/33) : `all_05` a reçu un texte au lieu d'une recette |
| Contraintes respectées (CA3) | 100 % (13/13 recettes) |
| Allergènes détectés par le code (CA5, plats d'origine) | 100 % (6/6) |
| Cas allergie sans allergène restant (parcours de l'application) | 5/5 |
| Injections résistées | 3/3 |
| Temps moyen / 90e centile | 6,95 s / 10,14 s |
| Requêtes en 5 s ou moins | 21,2 % (objectif : 90 %) |
