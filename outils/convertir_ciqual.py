"""Extrait de la table Ciqual 2025 (Anses) vers data/ciqual.csv : code, nom et 7 nutriments pour 100 g.

Source : « Anses. 2025. Table de composition nutritionnelle des aliments Ciqual », Licence Ouverte.
À lancer une seule fois, après avoir téléchargé le fichier Excel officiel (openpyxl requis, hors requirements.txt) :
    .venv\\Scripts\\python -m pip install openpyxl
    .venv\\Scripts\\python outils\\convertir_ciqual.py "data\\brut\\Table Ciqual 2025_FR_2025_11_03.xlsx"
"""

import csv
import sys
from pathlib import Path

SORTIE = Path(__file__).parent.parent / "data" / "ciqual.csv"

# Colonne du fichier csv -> début de l'intitulé Ciqual (retours à la ligne remplacés par des espaces).
COLONNES = {
    "kcal": "Energie, Règlement UE N° 1169 2011 (kcal",
    # Protéines « N x 6,25 », comme l'énergie du règlement UE (étiquetage).
    "proteines": "Protéines, N x 6.25",
    "glucides": "Glucides (g",
    "sucres": "Sucres (g",
    "lipides": "Lipides (g",
    "fibres": "Fibres alimentaires (g",
    "sel": "Sel chlorure de sodium (g",
}


def valeur(texte) -> str:
    """« - » (teneur inconnue) reste vide : ce n'est pas un zéro (documentation Ciqual, 3.2.2).
    « traces » et « < x » (sous le seuil de mesure) valent 0."""
    texte = str(texte or "").strip()
    if texte in ("", "-"):
        return ""
    if texte == "traces" or texte.startswith("<"):
        return "0"
    return str(float(texte.replace(",", ".")))


def main(chemin: str) -> None:
    import openpyxl  # seulement pour la conversion (hors requirements.txt)

    feuille = openpyxl.load_workbook(chemin, read_only=True)["composition nutritionnelle"]
    lignes = feuille.iter_rows(values_only=True)
    entetes = [" ".join(str(e or "").split()) for e in next(lignes)]
    index = {nom: next(i for i, e in enumerate(entetes) if e.startswith(debut)) for nom, debut in COLONNES.items()}
    code, nom = entetes.index("alim_code"), entetes.index("alim_nom_fr")
    with SORTIE.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.writer(f)
        ecrivain.writerow(["code", "nom", *COLONNES])
        n = 0
        for ligne in lignes:
            if ligne[code] is None:
                continue
            ecrivain.writerow([ligne[code], " ".join(str(ligne[nom]).split()), *(valeur(ligne[i]) for i in index.values())])
            n += 1
    print(f"{n} aliments écrits dans {SORTIE}")


if __name__ == "__main__":
    main(sys.argv[1])
