"""Client LLM indépendant du fournisseur : liste de modèles Gemini et Groq, du meilleur au moins bon."""

import logging
import math
import os
import re
import time

from dotenv import load_dotenv
from openai import APIError, APITimeoutError, NotFoundError, OpenAI, RateLimitError

load_dotenv()

logger = logging.getLogger(__name__)

DELAI_MAX_S = 20
# Mise de côté quand le fournisseur n'indique pas de délai (quota) ou après un délai dépassé.
PAUSE_PAR_DEFAUT_S = 60

GEMINI = {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "cle": "GEMINI_API_KEY"}
GROQ = {"base_url": "https://api.groq.com/openai/v1", "cle": "GROQ_API_KEY"}

# Ordre d'essai : d'abord les modèles fiables et rapides (1 à 3 s), puis les Gemini 3.x Flash,
# souvent surchargés, lents (6 à 20 s) et à très petit quota, puis le plus petit modèle.
# Chaque modèle a son propre quota gratuit.
# "options" : paramètres propres au modèle (réflexion réduite pour répondre plus vite).
FOURNISSEURS = [
    {**GEMINI, "modele": "gemini-2.5-flash", "options": {"reasoning_effort": "none"}},
    {**GROQ, "modele": "openai/gpt-oss-120b", "options": {"reasoning_effort": "low"}},
    {**GEMINI, "modele": "gemini-3.5-flash-lite", "options": {"reasoning_effort": "low"}},
    {**GROQ, "modele": "qwen/qwen3.8-27b", "options": {"reasoning_effort": "none"}},
    {**GEMINI, "modele": "gemini-3.1-flash-lite", "options": {"reasoning_effort": "none"}},
    {**GEMINI, "modele": "gemini-3.8-flash", "options": {"reasoning_effort": "low"}},
    {**GEMINI, "modele": "gemini-3.7-flash", "options": {"reasoning_effort": "low"}},
    {**GEMINI, "modele": "gemini-3.6-flash", "options": {"reasoning_effort": "low"}},
    {**GEMINI, "modele": "gemini-3.5-flash", "options": {"reasoning_effort": "low"}},
    {**GEMINI, "modele": "gemini-3-flash-preview", "options": {"reasoning_effort": "low"}},
    {**GROQ, "modele": "openai/gpt-oss-20b", "options": {"reasoning_effort": "low"}},
]

# Modèle -> instant (time.monotonic) avant lequel on ne l'essaie plus.
_mis_de_cote: dict[str, float] = {}


class LLMIndisponible(Exception):
    """Aucun fournisseur n'a pu répondre."""


def _appeler(fournisseur: dict, messages: list[dict]) -> str:
    cle = os.getenv(fournisseur["cle"])
    if not cle:
        raise LLMIndisponible(f"{fournisseur['cle']} manquant")
    client = OpenAI(
        base_url=fournisseur["base_url"], api_key=cle, timeout=DELAI_MAX_S, max_retries=0
    )
    reponse = client.chat.completions.create(
        model=fournisseur["modele"],
        messages=messages,
        temperature=float(os.getenv("LLM_TEMPERATURE", "0.3")),
        response_format={"type": "json_object"},
        **fournisseur["options"],
    )
    texte = reponse.choices[0].message.content
    if not texte:
        raise LLMIndisponible("réponse vide")
    return texte


def _delai_annonce(erreur: RateLimitError) -> float | None:
    """Délai de reprise donné par le fournisseur : en-tête retry-after, ou retryDelay de Gemini."""
    entete = erreur.response.headers.get("retry-after")
    if entete:
        try:
            return float(entete)
        except ValueError:
            pass
    trouve = re.search(r"retryDelay\W+([\d.]+)s", str(erreur.body))
    return float(trouve.group(1)) if trouve else None


def _duree_mise_de_cote(erreur: Exception) -> float | None:
    """Durée pendant laquelle sauter le modèle après cette erreur (None : pas de mise de côté)."""
    if isinstance(erreur, RateLimitError):
        return _delai_annonce(erreur) or PAUSE_PAR_DEFAUT_S
    if isinstance(erreur, NotFoundError):
        return math.inf
    if isinstance(erreur, APITimeoutError):
        return PAUSE_PAR_DEFAUT_S
    return None


def repondre(messages: list[dict]) -> str:
    """Envoie les messages (format OpenAI) au premier modèle disponible qui répond."""
    for fournisseur in FOURNISSEURS:
        modele = fournisseur["modele"]
        if _mis_de_cote.get(modele, 0) > time.monotonic():
            continue
        try:
            texte = _appeler(fournisseur, messages)
            logger.info("Réponse de %s", modele)
            return texte
        except (APIError, LLMIndisponible) as erreur:
            logger.warning("Échec de %s : %s", modele, type(erreur).__name__)
            duree = _duree_mise_de_cote(erreur)
            if duree:
                _mis_de_cote[modele] = time.monotonic() + duree
                logger.info("%s mis de côté pendant %.0f s", modele, duree)
    raise LLMIndisponible("tous les fournisseurs ont échoué")
