"""Valeurs nutritionnelles d'une recette, calculées par le code à partir de la table Ciqual (jamais par le LLM).

Ingrédients comptés crus, valeurs pour 100 g de partie comestible, pertes à la cuisson ignorées.
"""

import csv
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pydantic import BaseModel

from src.allergenes import _contient, normaliser
from src.schemas import Ingredient, Recette

_DATA = Path(__file__).parent.parent / "data"
SOURCE = "Anses. 2025. Table de composition nutritionnelle des aliments Ciqual"
NUTRIMENTS = {
    "kcal": "Énergie (kcal)",
    "proteines": "Protéines (g)",
    "glucides": "Glucides (g)",
    "sucres": "dont sucres (g)",
    "lipides": "Lipides (g)",
    "fibres": "Fibres (g)",
    "sel": "Sel (g)",
}
MOTS_VIDES = {"de", "d", "du", "des", "la", "le", "l", "les", "en", "a", "au", "aux", "et", "ou", "avec", "pour"}
# Féminins ramenés au masculin pour comparer « gingembre frais » et « Gingembre, racine fraîche ».
FEMININS = {"crue": "cru", "fraiche": "frai", "seche": "sec"}
# Aliments préparés : écartés quand l'ingrédient ne le demande pas (les ingrédients sont pesés crus).
PREPARES = {"cuit", "cuite", "cuisine", "cuisinee", "bouilli", "frit", "frite", "grille", "grillee", "roti", "rotie", "sale", "salee"}
UNITES_A_LA_PIECE = {("piece",), ("branche",)}
# Calcul « fiable » si les ingrédients non comptés pèsent au plus 10 % du poids connu de la recette.
PART_NON_COMPTEE_MAX = 0.10


@dataclass(frozen=True)
class Aliment:
    code: str
    nom: str
    valeurs: dict  # nutriment -> valeur pour 100 g, None si la teneur est inconnue (« - » dans Ciqual)
    mots: frozenset
    tete: frozenset  # mots avant la première virgule : « Oignon, cru » -> {oignon}


class Bilan(BaseModel):
    par_portion: dict[str, float]
    incomplets: list[str]  # nutriments dont une teneur est inconnue pour un ingrédient compté
    non_comptes: list[str]  # ingrédients sans poids ou sans aliment Ciqual
    fiable: bool


def mots(texte: str) -> tuple[str, ...]:
    """Mots normalisés (minuscules, sans accents, singulier), sans les mots vides."""
    return tuple(FEMININS.get(m, m) for m in normaliser(texte) if m not in MOTS_VIDES)


@cache
def table() -> dict[str, Aliment]:
    with (_DATA / "ciqual.csv").open(encoding="utf-8") as f:
        return {
            ligne["code"]: Aliment(
                code=ligne["code"],
                nom=ligne["nom"],
                valeurs={n: float(ligne[n]) if ligne[n] else None for n in NUTRIMENTS},
                mots=frozenset(mots(ligne["nom"])),
                tete=frozenset(mots(ligne["nom"].split(",")[0])),
            )
            for ligne in csv.DictReader(f)
        }


@cache
def _poids() -> tuple[dict, dict]:
    brut = json.loads((_DATA / "poids_unitaires.json").read_text(encoding="utf-8"))
    unites = {normaliser(u): g for u, g in brut["unites"].items()}
    pieces = {mots(p): g for p, g in brut["pieces"].items()}
    return unites, pieces


@cache
def _correspondances() -> dict[tuple, str]:
    """Noms d'ingrédients reliés à la main à un aliment Ciqual (noms vagues, ingrédients marocains)."""
    with (_DATA / "correspondances_ciqual.csv").open(encoding="utf-8") as f:
        return {mots(ligne["nom"]): ligne["code"] for ligne in csv.DictReader(f)}


def en_grammes(ingredient: Ingredient) -> float | None:
    """Poids de l'ingrédient, ou None si l'unité ou le poids d'une pièce est inconnu."""
    unites, pieces = _poids()
    unite = normaliser(ingredient.unite)
    if unite in unites:
        return ingredient.quantite * unites[unite]
    if unite in UNITES_A_LA_PIECE:
        nom = mots(ingredient.nom)
        # Le nom le plus long l'emporte : « citron vert » avant « citron ».
        connus = sorted((p for p in pieces if _contient(nom, p)), key=len, reverse=True)
        if connus:
            return ingredient.quantite * pieces[connus[0]]
    return None


def correspondance(nom: str, n: int = 3) -> tuple[list[Aliment], bool]:
    """Aliments Ciqual les plus proches (n au plus) et vrai si le premier est sûr (pas de confirmation)."""
    # Les précisions entre parenthèses (« fines herbes (persil, ciboulette) ») ne servent pas à chercher.
    cle = mots(re.sub(r"\(.*?\)", " ", nom))
    if cle in _correspondances():
        return [table()[_correspondances()[cle]]], True
    demandes = set(cle)
    if not demandes:
        return [], False

    def score(a: Aliment) -> tuple:
        # Part des mots retrouvés, aliment non préparé (sauf demande), nom principal identique
        # (« Oeuf cru » pour « oeuf »), aliment cru, échantillon national plutôt que régional
        # (« prélevé à la Martinique »), nom court.
        return (
            len(demandes & a.mots) / len(demandes),
            not (PREPARES & a.mots) - demandes,
            a.tete - {"cru"} == demandes,
            "cru" in a.mots,
            "prelevee" not in a.mots,
            -len(a.mots),
        )

    classes = sorted((a for a in table().values() if demandes & a.mots), key=score, reverse=True)[:n]
    sur = bool(classes) and score(classes[0])[:3] == (1.0, True, True)
    return classes, sur


def calculer(recette: Recette, codes: list[str | None]) -> Bilan:
    """Valeurs par portion. codes[i] : aliment Ciqual choisi pour l'ingrédient i (None : non compté)."""
    totaux = dict.fromkeys(NUTRIMENTS, 0.0)
    incomplets, non_comptes = set(), []
    poids_connu = poids_non_compte = 0.0
    poids_inconnu = False
    for ingredient, code in zip(recette.ingredients, codes, strict=True):
        grammes = en_grammes(ingredient)
        if grammes is None:
            poids_inconnu = True
            non_comptes.append(ingredient.nom)
            continue
        poids_connu += grammes
        if code is None:
            poids_non_compte += grammes
            non_comptes.append(ingredient.nom)
            continue
        for nutriment, valeur in table()[code].valeurs.items():
            if valeur is None:
                incomplets.add(nutriment)
            else:
                totaux[nutriment] += valeur * grammes / 100
    fiable = not poids_inconnu and poids_non_compte <= PART_NON_COMPTEE_MAX * poids_connu
    return Bilan(
        par_portion={n: v / recette.portions for n, v in totaux.items()},
        incomplets=[n for n in NUTRIMENTS if n in incomplets],
        non_comptes=non_comptes,
        fiable=fiable,
    )
