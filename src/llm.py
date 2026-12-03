"""Client LLM indépendant du fournisseur : Gemini, un second modèle Gemini, puis Groq en secours."""

import logging
import os

from dotenv import load_dotenv
from openai import APIError, OpenAI

load_dotenv()

logger = logging.getLogger(__name__)

DELAI_MAX_S = 20

# Ordre d'essai. "options" : paramètres propres au fournisseur.
FOURNISSEURS = [
    {
        "nom": "gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "cle": "GEMINI_API_KEY",
        "modele": "GEMINI_MODEL",
        # Désactive la réflexion de Gemini Flash : ~6 s au lieu de 11 à 18 s.
        "options": {"reasoning_effort": "none"},
    },
    {
        # Autre modèle Gemini : quota gratuit séparé (le quota est compté par modèle).
        "nom": "gemini_secours",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "cle": "GEMINI_API_KEY",
        "modele": "GEMINI_MODEL_SECOURS",
        # Pas de reasoning_effort : gemini-3.5-flash-lite le refuse (erreur 400).
        "options": {},
    },
    {
        "nom": "groq",
        "base_url": "https://api.groq.com/openai/v1",
        "cle": "GROQ_API_KEY",
        "modele": "GROQ_MODEL",
        "options": {},
    },
]


class LLMIndisponible(Exception):
    """Aucun fournisseur n'a pu répondre."""


def _appeler(fournisseur: dict, messages: list[dict]) -> str:
    cle = os.getenv(fournisseur["cle"])
    modele = os.getenv(fournisseur["modele"])
    if not cle or not modele:
        raise LLMIndisponible(f"{fournisseur['cle']} ou {fournisseur['modele']} manquant")
    client = OpenAI(
        base_url=fournisseur["base_url"], api_key=cle, timeout=DELAI_MAX_S, max_retries=0
    )
    reponse = client.chat.completions.create(
        model=modele,
        messages=messages,
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.3")),
        response_format={"type": "json_object"},
        **fournisseur["options"],
    )
    texte = reponse.choices[0].message.content
    if not texte:
        raise LLMIndisponible("réponse vide")
    return texte


def repondre(messages: list[dict]) -> str:
    """Envoie les messages (format OpenAI) au premier fournisseur qui répond."""
    for fournisseur in FOURNISSEURS:
        try:
            texte = _appeler(fournisseur, messages)
            logger.info("Réponse de %s", fournisseur["nom"])
            return texte
        except (APIError, LLMIndisponible) as erreur:
            logger.warning("Échec de %s : %s", fournisseur["nom"], type(erreur).__name__)
    raise LLMIndisponible("tous les fournisseurs ont échoué")
