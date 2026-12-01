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

## Lancement (disponible à partir de l'Étape 2)

```powershell
.venv\Scripts\python -m streamlit run app.py
```

## Tests

```powershell
.venv\Scripts\python -m pytest
```

Plan du projet : `projet.md`. Avancement : `progression.md`.
