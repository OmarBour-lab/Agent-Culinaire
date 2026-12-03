# Projet : Agent Culinaire (GenAItext)

> Document de référence pour réaliser le projet avec Claude Code.
> **Règle de travail : avancer étape par étape, dans l'ordre. Ne pas commencer une étape tant que la précédente n'est pas validée.**

---

## 1. Objectif

Un **chatbot culinaire en français** qui :
- donne une recette précise à partir d'un nom de plat ;
- propose des recettes à partir des ingrédients disponibles (pour lutter contre le gaspillage) ;
- respecte les contraintes de l'utilisateur (temps, niveau, matériel, régime, budget) ;
- propose des substitutions d'ingrédients ;
- signale de façon fiable les allergènes déclarés par l'utilisateur.

**Priorité absolue : le chatbot de recettes.** Le suivi nutritionnel, les carences et le modèle local sont **secondaires** (section 8).

Public visé : les personnes qui manquent d'idées ou de temps pour cuisiner et qui commandent plutôt que d'utiliser ce qu'elles ont.

---

## 2. Contraintes

- **100 % gratuit** : modèles, données, hébergement.
- **Langue** : français en priorité.
- **Principe central : le LLM rédige, le code vérifie et calcule.**
  - Le LLM génère les recettes au format structuré (JSON).
  - La détection des allergènes et, plus tard, le calcul nutritionnel sont faits **par du code déterministe**, jamais par le LLM.
- **Confidentialité** : aucune donnée personnelle identifiante dans les prompts. On envoie seulement des contraintes anonymes (ex. « éviter : arachide »). L'offre gratuite de Gemini peut utiliser les données pour l'entraînement en dehors de l'EEE, ce qui inclut le Maroc.
- **Avertissement permanent** : « Cet outil ne remplace pas un avis médical ou diététique. »

---

## 3. Stack technique

| Élément | Choix |
|---|---|
| Langage | Python 3.11+ |
| Interface | Streamlit (`st.chat_message`, `st.chat_input`, barre latérale des conversations, pages « Mes préférences » et « Mes recettes ») |
| Client LLM | Bibliothèque `openai` (format compatible OpenAI pour tous les fournisseurs) |
| LLM | Modèles gratuits Google Gemini (**Flash**, Google AI Studio) et Groq (modèles ouverts), essayés dans un seul ordre de bascule défini dans `src/llm.py` (depuis l'Étape 8) |
| Stockage | `localStorage` du navigateur (profil, conversations, recettes enregistrées), voir Étape 5 bis |
| Validation des données | `pydantic` |
| Tests | `pytest` et un script d'évaluation maison |
| Hébergement | Streamlit Community Cloud (gratuit) |

### Endpoints compatibles OpenAI

| Fournisseur | `base_url` |
|---|---|
| Gemini | `https://generativelanguage.googleapis.com/v1beta/openai/` |
| Groq | `https://api.groq.com/openai/v1` |
| Ollama (secondaire, à la fin) | `http://localhost:11434/v1` |

Les noms exacts des modèles changent souvent : ils sont listés avec leurs options dans `src/llm.py` (`FOURNISSEURS`) et doivent être vérifiés dans AI Studio et la console Groq. Le modèle **Pro** de Gemini est à éviter, car son quota gratuit est très réduit.

### Variables d'environnement (`.env`, jamais versionné)

```
GEMINI_API_KEY=...
GROQ_API_KEY=...
LLM_TEMPERATURE=0.3
```

Fournir un fichier `.env.example` sans les clés.

---

## 4. Sources de données

| Besoin | Source | Remarque |
|---|---|---|
| Recettes | Générées par le LLM | Pas de droits d'auteur, pas d'API payante, pas de scraping |
| Allergènes | Règlement UE 1169/2011, annexe II (14 allergènes) | Codés à la main dans `data/allergenes.json` avec des mots-clés en français |
| Nutrition (secondaire) | Table CIQUAL (ANSES), environ 3 484 aliments, gratuite, en français | Téléchargement manuel depuis le site Ciqual, citer la source |
| Ingrédients locaux (secondaire) | `data/ingredients_locaux.csv`, saisi à la main | Environ 20 lignes : smen, ras el hanout, khlii… Les plats (tajine…) se décomposent en ingrédients déjà présents dans CIQUAL |
| Apports de référence (secondaire) | ANSES | Seulement 4 à 5 nutriments : fer, calcium, fibres, vitamine D, protéines |

**Abandonnés** : USDA, Open Food Facts, Spoonacular, Edamam, Recipe1M (contraintes de licence, de quota ou de traduction sans bénéfice pour le MVP).

### Format de `data/allergenes.json`

```json
{
  "arachide": ["arachide", "cacahuète", "cacahouète", "beurre de cacahuète"],
  "gluten": ["blé", "farine", "semoule", "orge", "seigle", "pain", "pâtes", "couscous", "msemen"],
  "lait": ["lait", "beurre", "crème", "fromage", "yaourt", "smen", "lben"],
  "oeufs": ["oeuf", "œuf", "jaune d'oeuf", "blanc d'oeuf", "mayonnaise"]
}
```

Les 14 entrées sont : céréales contenant du gluten, crustacés, œufs, poissons, arachides, soja, lait, fruits à coque, céleri, moutarde, graines de sésame, sulfites, lupin, mollusques. La détection compare les ingrédients **normalisés** (minuscules, sans accents, singulier).

---

## 5. Architecture

```
agent-culinaire/
├── app.py                  # Interface Streamlit
├── src/
│   ├── llm.py              # Client LLM : Gemini -> Groq en secours (-> Ollama plus tard)
│   ├── prompts.py          # System prompt et gabarits (versionnés)
│   ├── schemas.py          # Modèles pydantic : Recette, Ingredient, ListeRecettes, TexteLibre
│   ├── recettes.py         # Génération et parsing des recettes
│   ├── allergenes.py       # Détection déterministe des allergènes
│   ├── securite.py         # Règles fixes de sécurité alimentaire (secondaire)
│   ├── stockage.py         # Profil, conversations et recettes dans le navigateur (localStorage)
│   └── nutrition.py        # Calcul CIQUAL (secondaire)
├── data/
│   ├── allergenes.json
│   └── (ciqual.csv, ingredients_locaux.csv : secondaires)
├── prompts/                # Historique des versions de prompts et de leurs scores
├── tests/
│   ├── jeu_de_test.json    # Environ 30 cas avec les résultats attendus
│   ├── test_allergenes.py
│   └── evaluer.py          # Évaluation automatique -> rapport de scores
├── requirements.txt
├── .env.example
└── README.md
```

### Flux d'une requête

```
Utilisateur -> app.py -> llm.py (system prompt + contraintes + historique)
           -> réponse JSON -> schemas.py (validation pydantic)
           -> allergenes.py (vérification contre le profil)
           -> affichage : recette + alertes visibles
```

### Schéma JSON d'une recette

```json
{
  "nom": "Tajine de poulet aux olives",
  "portions": 4,
  "temps_preparation_min": 20,
  "temps_cuisson_min": 60,
  "difficulte": "facile",
  "materiel": ["tajine ou cocotte"],
  "ingredients": [
    {"nom": "poulet", "quantite": 1200, "unite": "g"},
    {"nom": "oignon", "quantite": 2, "unite": "pièce"}
  ],
  "ingredients_manquants": [],
  "etapes": ["...", "..."],
  "conseils": "..."
}
```

Pour une recherche à partir d'ingrédients, le LLM renvoie `{"recettes": [ ... 2 à 5 recettes ... ]}`. Les recettes contiennent du texte rédigé (étapes, conseils), mais **l'affichage est construit à partir du JSON**.

---

## 6. Étapes du MVP (dans l'ordre)

### Étape 1 : Fondations
- [x] Structure du projet, `requirements.txt`, `.env.example`, `.gitignore`, README minimal
- [x] `progression.md` créé selon le modèle de la section 11
- [x] `data/allergenes.json` complet (14 allergènes, mots-clés en français, en incluant les ingrédients marocains courants)
- [x] `tests/jeu_de_test.json` : environ 30 cas
  - 5 recettes par nom (ex. « tajine de poulet », « harira », « omelette »)
  - 10 listes de 3 à 8 ingrédients
  - 10 cas avec contraintes (temps, régime végétarien ou halal, matériel limité, budget)
  - 5 cas avec allergie déclarée

**Validé quand** : le projet s'installe avec `pip install -r requirements.txt` et le jeu de test existe.

### Étape 2 : Chatbot minimal
- [x] `llm.py` : client `openai` vers Gemini, **bascule automatique vers Groq** en cas d'erreur, de quota ou de délai dépassé
- [x] `prompts.py` : system prompt (assistant culinaire, français, ton simple, toujours quantités, étapes, temps et portions, refus poli des sujets hors cuisine)
- [x] `app.py` : interface de chat Streamlit, historique de conversation conservé dans `st.session_state` et renvoyé au modèle
- [x] Message d'erreur clair si les deux fournisseurs échouent

**Validé quand** : on peut demander une recette, puis « remplace le beurre », et la recette en cours est modifiée (EF1, EF2).

### Étape 3 : Recettes structurées
- [x] `schemas.py` : modèles pydantic `Ingredient`, `Recette`, `ListeRecettes`
- [x] Sortie JSON forcée (`response_format` ou consigne stricte), avec parsing, validation et **une seule nouvelle tentative** si le JSON est invalide
- [x] Recette par nom (EF3) et 2 à 5 recettes à partir d'ingrédients, avec les ingrédients manquants signalés (EF4)
- [x] Affichage propre : titre, portions, temps, liste des ingrédients, étapes numérotées
- [x] Le texte libre reste possible pour les questions qui ne sont pas des recettes (« comment conserver la coriandre ? »)

**Validé quand** : les cas « recette par nom » et « à partir d'ingrédients » du jeu de test donnent un JSON valide.

### Étape 4 : Contraintes et substitutions
- [x] Page « Mes préférences » (barre latérale jusqu'à l'Étape 5 bis) : temps disponible, niveau, matériel, régime (aucun, végétarien, végan, halal, sans gluten…), budget approximatif
- [x] Injection des contraintes dans le prompt (EF5)
- [x] Substitution d'un ingrédient avec mise à jour de la recette (EF6)

**Validé quand** : au moins 95 % des recettes du jeu de test respectent les contraintes.

### Étape 5 : Allergènes (en code, pas par le LLM)
- [x] Profil dans la barre latérale : allergies cochées parmi les 14, enregistrées en SQLite **après une case de consentement explicite**
- [x] Les allergies sont aussi transmises au LLM (« éviter : … ») pour qu'il les évite
- [x] **Double vérification** : `allergenes.py` analyse les ingrédients du JSON et affiche une **alerte rouge bien visible** en cas de correspondance (EF9, EF11)
- [x] `tests/test_allergenes.py` : tests unitaires (synonymes, accents, pluriels, ingrédients composés)

**Validé quand** : 100 % des allergènes du jeu de test sont détectés (CA5).

### Étape 5 bis : Profil, conversations et recettes enregistrés (dans le navigateur)
Tout est stocké dans le navigateur de chaque personne (`localStorage`), **après une case de consentement explicite** : propre à chacun, conservé d'une visite à l'autre, sans compte ni donnée personnelle sur le serveur, et non effacé par les redémarrages de l'hébergeur. Ce stockage remplace SQLite côté serveur (`db.py`).
- [x] Profil complet enregistré et rechargé à la visite suivante : contraintes (temps, niveau, matériel, régime, budget) et allergies
- [x] Conversations enregistrées : liste des conversations passées, reprise d'une conversation là où elle s'était arrêtée, nouvelle conversation, suppression
- [x] Recettes enregistrées : bouton « Enregistrer cette recette », liste des recettes, réaffichage complet (avec les alertes d'allergènes recalculées), suppression
- [x] Bouton « Supprimer toutes mes données »

**Validé quand** : après fermeture du navigateur et retour plus tard, le profil, les conversations (reprises) et les recettes enregistrées sont retrouvés ; un autre navigateur a ses propres données ; la suppression efface tout.

**Limites assumées** : pas de synchronisation entre appareils, et vider les données du navigateur efface tout. Des comptes avec une base en ligne pourront venir après le MVP.

### Étape 6 : Fiabilisation, évaluation et déploiement
- [x] `tests/evaluer.py` : exécute les 30 cas et produit un rapport (JSON valide en %, contraintes respectées en %, allergènes détectés en %, temps de réponse moyen et 90e centile)
- [x] Prompts versionnés dans `prompts/` avec leur score
- [x] Avertissement « ne remplace pas un avis médical » visible
- [x] Protection simple contre l'injection de prompt (instructions système séparées, entrée utilisateur jamais traitée comme une consigne système)
- [x] Déploiement sur Streamlit Community Cloud (clés dans les *secrets*)

**Validé quand** : l'application déployée passe les scénarios CA1 à CA5 et le rapport d'évaluation est généré.

**✅ Fin du MVP. L'application est complète et présentable.**

---

## 7. Critères d'acceptation du MVP

| Réf. | Critère |
|---|---|
| CA1 | Une recette demandée par son nom contient les ingrédients avec quantités, les étapes, le temps et le nombre de portions |
| CA2 | Avec 3 à 8 ingrédients, l'agent propose 2 à 5 recettes, dont au moins 85 % sont jugées réalisables, avec les ingrédients manquants signalés |
| CA3 | Au moins 95 % des recettes respectent les contraintes données (temps, régime, matériel) |
| CA4 | Une substitution donne une alternative cohérente et met à jour la recette |
| CA5 | 100 % des allergènes déclarés sont détectés et signalés par une alerte visible |
| Qualité | JSON valide dans au moins 95 % des cas, temps de réponse ≤ 5 s pour 90 % des requêtes (avec l'API cloud) |

---

## 8. Fonctionnalités secondaires (après le MVP, dans cet ordre)

1. **Suivi nutritionnel (EF12)** : bouton « J'ai cuisiné cette recette », correspondance des ingrédients avec CIQUAL (recherche floue sur les noms français, confirmation si le résultat est ambigu), calcul des calories, glucides, sucres, protéines, lipides, fibres et sel par portion, enregistrement dans le navigateur (comme à l'Étape 5 bis). Mentionner le niveau de confiance si un ingrédient n'est pas trouvé.
2. **Modèles LLM supplémentaires** : ajouter d'autres modèles gratuits dans `llm.py` (compatibles OpenAI, le reste du code ne sait toujours pas quel modèle répond), pour réduire les pannes (erreurs 503 de Gemini, quota de Groq) et le temps de réponse. Modèles, ordre de bascule et éventuel choix dans l'interface : à préciser dans le plan de l'étape.
3. **Historique et favoris (EF13, EF15, EF22)** : ajustement de la portion consommée, suppression d'une entrée. Les recettes enregistrées et la reprise des conversations sont faites à l'Étape 5 bis.
4. **Bilans (EF16, EF17)** : bilan journalier et hebdomadaire avec un graphique, objectif calorique.
5. **Carences (EF18-EF20)** : moyenne sur 7 jours comparée aux références ANSES pour 4 à 5 nutriments, puis injection dans le prompt (« privilégier des recettes riches en fer ») avec une explication pour l'utilisateur.
6. **Sécurité alimentaire (EF10)** : règles fixes dans `securite.py` (volaille bien cuite, œufs crus, conservation des restes) qui ajoutent un avertissement.
7. **Anti-gaspillage (EF7)** : l'utilisateur signale les ingrédients proches de la péremption, et l'agent les met en priorité.
8. **Données personnelles (EF23)** : export JSON (la suppression complète est faite à l'Étape 5 bis).
9. **Modèle local (en dernier)** : Ollama avec `qwen3:4b` (mode « thinking » désactivé) ou `gemma3:4b` en alternative.
   - Machine cible : RTX A500 Laptop (4 Go de VRAM), i7-1360P. Un modèle de 4B en Q4 (environ 2,5 à 3 Go) tient entièrement dans le GPU, ce qui n'est pas le cas des modèles plus gros.
   - Interrupteur « Mode confidentiel (local) » dans l'interface. Il suffit d'ajouter `http://localhost:11434/v1` dans `llm.py`.
   - Compromis assumé : plus lent (environ 20 à 40 s par recette) et de qualité inférieure. Le critère des 5 s ne s'applique pas à ce mode.
   - Bonus : lancer `evaluer.py` sur les deux modèles et produire un tableau comparatif cloud/local (scores et temps).

**Hors périmètre** : photo, interactions médicamenteuses, pathologies (diabète, hypertension…), grossesse, troubles alimentaires, liste de courses, planification de menus, multilingue.

---

## 9. Risques principaux et réponses

| Risque | Réponse |
|---|---|
| Hallucinations (quantités, cuissons) | Température basse, JSON validé, jeu de test, prompts versionnés |
| Allergène non détecté | Détection par le code, double vérification, tests unitaires, avertissement |
| Quota ou panne de l'API | Bascule Gemini -> Groq, message d'erreur clair |
| Injection de prompt | Séparation des instructions, sorties limitées au schéma JSON |
| Données de santé | Consentement explicite, données anonymes dans les prompts, stockage dans le navigateur de la personne (Étape 5 bis) |
| Périmètre trop ambitieux | MVP strict (section 6), secondaires dans l'ordre (section 8) |

---

## 10. Conventions pour Claude Code

- Code et commentaires **en français** pour les noms métier (`recette`, `ingredients`), en anglais accepté pour la technique.
- Une étape = une branche ou un commit clair, avec tests avant de passer à la suite.
- Ne jamais committer `.env` ni de clé API.
- Toute modification du system prompt : créer une nouvelle version dans `prompts/` et relancer `evaluer.py`.
- Garder `llm.py` indépendant du fournisseur : le reste du code ne doit jamais savoir quel modèle répond.
- **Mettre à jour `progression.md` à la fin de chaque session de travail** (voir section 11).

---

## 11. Suivi de progression : `progression.md`

Fichier à la racine, **lu au début de chaque session et mis à jour à la fin de chaque session** (ou après chaque étape validée). `projet.md` est le plan, alors que `progression.md` est le journal de ce qui a réellement été fait. En cas d'écart avec le plan, l'écart est noté dans `progression.md`, et `projet.md` n'est modifié qu'avec mon accord.

### Modèle

```markdown
# Progression : Agent Culinaire

_Dernière mise à jour : AAAA-MM-JJ (Étape N)_

## État actuel
- Étape en cours : N (nom)
- Statut : en cours / validée / bloquée
- Résumé en 2-3 lignes de ce qui fonctionne aujourd'hui

## Étapes
- [x] Étape 1 : Fondations (validée le AAAA-MM-JJ)
- [ ] Étape 2 : Chatbot minimal
- ...

## Décisions prises
| Date | Décision | Raison | Alternatives écartées |
|---|---|---|---|
| AAAA-MM-JJ | ex. modèle Gemini = gemini-x-flash | quota gratuit suffisant | Pro (quota trop faible) |

## Écarts par rapport à projet.md
- (ce qui a été fait différemment du plan, et pourquoi)

## Résultats de vérification
- Dernier rapport evaluer.py : JSON valide x %, contraintes x %, allergènes x %, temps p90 x s
- Tests pytest : x/y passent

## Problèmes connus / dette
- ...

## Prochaine action
- La toute prochaine chose à faire, assez précise pour reprendre sans contexte
```

### Règles
- Écrire des faits vérifiés, pas des intentions (« les tests passent » seulement après les avoir lancés).
- Une décision = une ligne dans le tableau, avec sa raison.
- Ne jamais effacer l'historique des décisions : on ajoute, on ne réécrit pas.
- Rester court : environ une page.
