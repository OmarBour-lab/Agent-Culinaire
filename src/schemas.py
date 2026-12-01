"""Modèles pydantic des réponses du LLM : recette, liste de recettes ou texte libre."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Modele(BaseModel):
    # Refuser les champs inconnus permet de distinguer les trois formats.
    model_config = ConfigDict(extra="forbid")


class Ingredient(Modele):
    nom: str
    quantite: float = Field(gt=0)
    unite: str


class Recette(Modele):
    nom: str
    portions: int = Field(gt=0)
    temps_preparation_min: int = Field(ge=0)
    temps_cuisson_min: int = Field(ge=0)
    difficulte: Literal["facile", "moyen", "difficile"]
    materiel: list[str]
    ingredients: list[Ingredient] = Field(min_length=1)
    ingredients_manquants: list[str]
    etapes: list[str] = Field(min_length=1)
    conseils: str = ""


class ListeRecettes(Modele):
    recettes: list[Recette] = Field(min_length=2, max_length=5)


class TexteLibre(Modele):
    texte: str = Field(min_length=1)


Reponse = Recette | ListeRecettes | TexteLibre
