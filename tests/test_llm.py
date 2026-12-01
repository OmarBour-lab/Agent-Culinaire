"""Tests de la bascule Gemini -> Groq, sans appel réseau."""

import httpx2
import openai
import pytest

from src import llm

MESSAGES = [{"role": "user", "content": "Une recette d'omelette ?"}]


def erreur_api():
    return openai.APIConnectionError(request=httpx2.Request("POST", "https://exemple.test"))


@pytest.fixture
def appels(monkeypatch):
    """Remplace _appeler. Chaque fournisseur reçoit un texte ou une exception."""
    resultats = {}
    noms_appeles = []

    def faux_appeler(fournisseur, messages):
        noms_appeles.append(fournisseur["nom"])
        resultat = resultats[fournisseur["nom"]]
        if isinstance(resultat, Exception):
            raise resultat
        return resultat

    monkeypatch.setattr(llm, "_appeler", faux_appeler)
    return resultats, noms_appeles


def test_gemini_repond_groq_non_appele(appels):
    resultats, noms = appels
    resultats.update(gemini="réponse gemini", groq="réponse groq")
    assert llm.repondre(MESSAGES) == "réponse gemini"
    assert noms == ["gemini"]


def test_bascule_vers_gemini_secours(appels):
    resultats, noms = appels
    resultats.update(gemini=erreur_api(), gemini_secours="réponse secours", groq="réponse groq")
    assert llm.repondre(MESSAGES) == "réponse secours"
    assert noms == ["gemini", "gemini_secours"]


@pytest.mark.parametrize("erreur", [erreur_api(), llm.LLMIndisponible("clé manquante")])
def test_bascule_vers_groq(appels, erreur):
    resultats, noms = appels
    resultats.update(gemini=erreur, gemini_secours=erreur, groq="réponse groq")
    assert llm.repondre(MESSAGES) == "réponse groq"
    assert noms == ["gemini", "gemini_secours", "groq"]


def test_tous_echouent(appels):
    resultats, _ = appels
    resultats.update(gemini=erreur_api(), gemini_secours=erreur_api(), groq=erreur_api())
    with pytest.raises(llm.LLMIndisponible):
        llm.repondre(MESSAGES)


def test_cle_manquante(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(llm.LLMIndisponible):
        llm._appeler(llm.FOURNISSEURS[0], MESSAGES)
