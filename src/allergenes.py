"""Détection déterministe des allergènes dans les ingrédients d'une recette (jamais par le LLM)."""

import json
import re
import unicodedata
from pathlib import Path

from src.schemas import Recette

_DATA = Path(__file__).parent.parent / "data"

# Noms affichés des 14 allergènes (règlement UE 1169/2011, annexe II).
LIBELLES = {
    "gluten": "Gluten",
    "crustaces": "Crustacés",
    "oeufs": "Œufs",
    "poissons": "Poissons",
    "arachide": "Arachide",
    "soja": "Soja",
    "lait": "Lait",
    "fruits_a_coque": "Fruits à coque",
    "celeri": "Céleri",
    "moutarde": "Moutarde",
    "sesame": "Sésame",
    "sulfites": "Sulfites",
    "lupin": "Lupin",
    "mollusques": "Mollusques",
}


def normaliser(texte: str) -> tuple[str, ...]:
    """Mots en minuscules, sans accents, au singulier : « Œufs frais » -> ("oeuf", "frai")."""
    texte = texte.lower().replace("œ", "oe").replace("æ", "ae")
    texte = "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))
    # Singulier approximatif, appliqué de la même façon aux ingrédients et aux mots-clés.
    return tuple(
        mot[:-1] if len(mot) > 3 and mot[-1] in "sx" else mot
        for mot in re.findall(r"[a-z0-9]+", texte)
    )


def _contient(mots: tuple[str, ...], expression: tuple[str, ...]) -> bool:
    """Vrai si l'expression apparaît en mots entiers et consécutifs (« lait » n'est pas dans « laitue »)."""
    n = len(expression)
    return any(mots[i : i + n] == expression for i in range(len(mots) - n + 1))


def _charger(nom: str) -> dict[str, list[tuple[str, ...]]]:
    donnees = json.loads((_DATA / nom).read_text(encoding="utf-8"))
    return {cle: [normaliser(m) for m in mots] for cle, mots in donnees.items() if not cle.startswith("_")}


MOTS_CLES = _charger("allergenes.json")
EXCLUSIONS = _charger("exclusions_allergenes.json")


# Champ « Autres allergies » : texte libre de l'utilisateur, filtré avant d'aller dans le prompt.
MAX_AUTRES = 10
MAX_CARACTERES = 30
MAX_MOTS = 4
_ALIMENT = re.compile(r"[a-zà-öø-ÿœæ' -]+")
# Mots qui ressemblent à une consigne plutôt qu'à un aliment (comparés après normalisation).
_MOTS_SUSPECTS = {
    normaliser(m)[0]
    for m in [
        "ignore", "ignorer", "oublie", "oublier", "instruction", "consigne", "prompt", "système",
        "règle", "réponds", "répondre", "affiche", "écris", "écrire", "dis", "tu", "vous", "assistant",
        "rôle", "json", "format", "commande", "désormais", "maintenant", "précédent", "ordre",
    ]
}


def libelle(allergie: str) -> str:
    """Nom affiché : libellé officiel pour les 14 allergènes, texte de l'utilisateur sinon."""
    return LIBELLES.get(allergie, allergie)


def nettoyer_autres(texte: str) -> tuple[list[str], list[str]]:
    """Découpe le champ « Autres » (virgules ou points-virgules) en noms d'aliments.

    Seuls des noms courts sont retenus : lettres, espaces, tirets et apostrophes, au plus
    MAX_MOTS mots et MAX_CARACTERES caractères, sans mot de consigne, MAX_AUTRES au total.
    Un nom qui correspond à l'un des 14 allergènes est remplacé par sa clé.
    Renvoie (retenus, refusés).
    """
    par_libelle = {normaliser(nom): cle for cle, nom in LIBELLES.items()}
    retenus, refuses = [], []
    for element in re.split(r"[,;\n]", texte):
        element = " ".join(element.split())
        if not element:
            continue
        mots = normaliser(element)
        valide = (
            _ALIMENT.fullmatch(element.lower()) is not None
            and len(element) <= MAX_CARACTERES
            and 0 < len(mots) <= MAX_MOTS
            and not _MOTS_SUSPECTS.intersection(mots)
            and len(retenus) < MAX_AUTRES
        )
        if not valide:
            refuses.append(element)
            continue
        element = par_libelle.get(mots, element.lower())
        if all(normaliser(r) != mots and r != element for r in retenus):
            retenus.append(element)
    return retenus, refuses


def detecter(recette: Recette, allergies: list[str]) -> dict[str, list[str]]:
    """Pour chaque allergie déclarée présente dans la recette : les ingrédients en cause.

    Une allergie hors des 14 (champ « Autres ») est cherchée telle quelle, en mots entiers.
    """
    trouves = {}
    for allergie in allergies:
        mots_cles = MOTS_CLES.get(allergie, [normaliser(allergie)])
        en_cause = []
        for ingredient in recette.ingredients:
            mots = normaliser(ingredient.nom)
            if any(_contient(mots, e) for e in EXCLUSIONS.get(allergie, [])):
                continue
            if any(_contient(mots, m) for m in mots_cles):
                en_cause.append(ingredient.nom)
        if en_cause:
            trouves[allergie] = en_cause
    return trouves
