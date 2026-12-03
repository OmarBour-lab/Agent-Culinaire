# Agent Culinaire

Chatbot culinaire en français : recettes par nom de plat ou à partir des ingrédients disponibles, contraintes (temps, niveau, matériel, régime, budget), substitutions et signalement des allergènes.

> Cet outil ne remplace pas un avis médical ou diététique.

## Installation (Windows, PowerShell)

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Renseigner ensuite les clés API dans `.env`.

Pour activer l'environnement : `.venv\Scripts\Activate.ps1`. Si PowerShell bloque le script, lancer d'abord `Set-ExecutionPolicy -Scope Process Bypass`.

## Lancement

```powershell
.venv\Scripts\python -m streamlit run app.py
```

## Tests

```powershell
.venv\Scripts\python -m pytest
```

## Données nutritionnelles

Valeurs calculées par le code (jamais par le LLM) à partir de la table Ciqual :
« Anses. 2025. Table de composition nutritionnelle des aliments Ciqual » (https://doi.org/10.57745/RDMHWY), Licence Ouverte.

- `data/ciqual.csv` : extrait (code, nom, 7 nutriments pour 100 g) produit par `outils/convertir_ciqual.py` à partir du fichier Excel officiel, placé dans `data/brut/` (non versionné).
- `data/correspondances_ciqual.csv` : noms d'ingrédients reliés à la main à un aliment Ciqual (noms vagues, ingrédients marocains).
- `data/poids_unitaires.json` : poids des unités et des pièces (USDA FoodData Central, domaine public, et conventions de cuisine).

Plan du projet : `projet.md`. Avancement : `progression.md`.
