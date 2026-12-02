"""Génération des réponses structurées : appel au LLM, parsing et validation."""

from pydantic import TypeAdapter, ValidationError

from src.allergenes import detecter, libelle
from src.llm import repondre
from src.schemas import Recette, Reponse

_validateur = TypeAdapter(Reponse)


class ReponseInvalide(Exception):
    """Le LLM n'a pas renvoyé un JSON valide, même après une nouvelle tentative."""


def parser(texte: str) -> Reponse:
    """Valide un texte JSON. Lève ValidationError s'il ne correspond à aucun format."""
    return _validateur.validate_json(texte)


def allergenes_trouves(reponse: Reponse, allergies: list[str]) -> dict[str, list[str]]:
    """Allergènes déclarés trouvés dans toutes les recettes de la réponse, avec les ingrédients en cause."""
    recettes = [reponse] if isinstance(reponse, Recette) else getattr(reponse, "recettes", [])
    trouves = {}
    for recette in recettes:
        for allergie, ingredients in detecter(recette, allergies).items():
            trouves.setdefault(allergie, []).extend(ingredients)
    return trouves


def generer(messages: list[dict], allergies: list[str] = ()) -> Reponse:
    """Réponse validée. Si le code y trouve un allergène déclaré, une seule demande de correction
    est envoyée au LLM. L'appelant vérifie de nouveau et affiche l'alerte s'il en reste."""
    reponse = _generer_valide(messages)
    trouves = allergenes_trouves(reponse, allergies)
    if not trouves:
        return reponse
    detail = "; ".join(f"{libelle(a)} ({', '.join(i)})" for a, i in trouves.items())
    correction = [
        {"role": "assistant", "content": reponse.model_dump_json()},
        {
            "role": "user",
            "content": f"Ta réponse contient des allergènes que je dois éviter : {detail}. "
            "Remplace ces ingrédients par des alternatives sans ces allergènes, renvoie la réponse "
            "complète au même format JSON et explique les remplacements dans \"conseils\".",
        },
    ]
    return _generer_valide(messages + correction)


def _generer_valide(messages: list[dict]) -> Reponse:
    """Interroge le LLM et renvoie une réponse validée (une seule nouvelle tentative)."""
    texte = repondre(messages)
    try:
        return parser(texte)
    except ValidationError as erreur:
        correction = [
            {"role": "assistant", "content": texte},
            {
                "role": "user",
                "content": "Ta réponse ne respecte pas le format JSON demandé. "
                f"Erreurs : {erreur.errors(include_url=False, include_input=False)}. "
                "Renvoie uniquement le JSON corrigé.",
            },
        ]
    try:
        return parser(repondre(messages + correction))
    except ValidationError as erreur:
        raise ReponseInvalide(str(erreur)) from erreur
