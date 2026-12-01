"""Génération des réponses structurées : appel au LLM, parsing et validation."""

from pydantic import TypeAdapter, ValidationError

from src.llm import repondre
from src.schemas import Reponse

_validateur = TypeAdapter(Reponse)


class ReponseInvalide(Exception):
    """Le LLM n'a pas renvoyé un JSON valide, même après une nouvelle tentative."""


def parser(texte: str) -> Reponse:
    """Valide un texte JSON. Lève ValidationError s'il ne correspond à aucun format."""
    return _validateur.validate_json(texte)


def generer(messages: list[dict]) -> Reponse:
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
