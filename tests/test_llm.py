"""Tests de la bascule entre modèles et de leur mise de côté, sans appel réseau."""

import math

import httpx2
import openai
import pytest

from src import llm

MESSAGES = [{"role": "user", "content": "Une recette d'omelette ?"}]
MODELES = [f["modele"] for f in llm.FOURNISSEURS]
REQUETE = httpx2.Request("POST", "https://exemple.test")


def erreur_api():
    return openai.APIConnectionError(request=REQUETE)


def erreur_statut(classe, statut, entetes=None, corps=None):
    reponse = httpx2.Response(statut, headers=entetes or {}, request=REQUETE)
    return classe("refus", response=reponse, body=corps)


@pytest.fixture
def appels(monkeypatch):
    """Remplace _appeler. Chaque modèle reçoit un texte ou une exception (par défaut : erreur)."""
    monkeypatch.setattr(llm, "_mis_de_cote", {})
    resultats = {}
    modeles_appeles = []

    def faux_appeler(fournisseur, messages):
        modeles_appeles.append(fournisseur["modele"])
        resultat = resultats.get(fournisseur["modele"], erreur_api())
        if isinstance(resultat, Exception):
            raise resultat
        return resultat

    monkeypatch.setattr(llm, "_appeler", faux_appeler)
    return resultats, modeles_appeles


def test_le_meilleur_repond_seul(appels):
    resultats, appeles = appels
    resultats.update({m: f"réponse {m}" for m in MODELES})
    assert llm.repondre(MESSAGES) == f"réponse {MODELES[0]}"
    assert appeles == MODELES[:1]


@pytest.mark.parametrize("erreur", [erreur_api(), llm.LLMIndisponible("clé manquante")])
def test_bascule_dans_l_ordre_jusqu_au_dernier(appels, erreur):
    resultats, appeles = appels
    resultats.update({m: erreur for m in MODELES[:-1]})
    resultats[MODELES[-1]] = "réponse du dernier"
    assert llm.repondre(MESSAGES) == "réponse du dernier"
    assert appeles == MODELES


def test_tous_echouent(appels):
    with pytest.raises(llm.LLMIndisponible):
        llm.repondre(MESSAGES)


def test_modeles_uniques():
    assert len(MODELES) == len(set(MODELES))


def test_quota_delai_gemini(appels):
    """Gemini indique le délai dans le corps (retryDelay) : le modèle est sauté pendant ce délai."""
    resultats, appeles = appels
    corps = [{"error": {"details": [{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "41039s"}]}}]
    resultats[MODELES[0]] = erreur_statut(openai.RateLimitError, 429, corps=corps)
    resultats[MODELES[1]] = "réponse"
    llm.repondre(MESSAGES)
    assert llm._mis_de_cote[MODELES[0]] == pytest.approx(llm.time.monotonic() + 41039, abs=5)
    appeles.clear()
    llm.repondre(MESSAGES)
    assert appeles == [MODELES[1]]


def test_quota_entete_retry_after():
    erreur = erreur_statut(openai.RateLimitError, 429, entetes={"retry-after": "12"})
    assert llm._duree_mise_de_cote(erreur) == 12


def test_quota_sans_delai_annonce():
    erreur = erreur_statut(openai.RateLimitError, 429, corps={"error": {"message": "quota"}})
    assert llm._duree_mise_de_cote(erreur) == llm.PAUSE_PAR_DEFAUT_S


def test_mises_de_cote_selon_l_erreur():
    assert llm._duree_mise_de_cote(erreur_statut(openai.NotFoundError, 404)) == math.inf
    assert llm._duree_mise_de_cote(openai.APITimeoutError(request=REQUETE)) == llm.PAUSE_PAR_DEFAUT_S
    assert llm._duree_mise_de_cote(erreur_statut(openai.InternalServerError, 503)) is None
    assert llm._duree_mise_de_cote(erreur_api()) is None
    assert llm._duree_mise_de_cote(llm.LLMIndisponible("réponse vide")) is None


def test_surcharge_503_reessaye_a_la_question_suivante(appels):
    resultats, appeles = appels
    resultats[MODELES[0]] = erreur_statut(openai.InternalServerError, 503)
    resultats[MODELES[1]] = "réponse"
    llm.repondre(MESSAGES)
    appeles.clear()
    llm.repondre(MESSAGES)
    assert appeles == MODELES[:2]


def test_retour_apres_la_mise_de_cote(appels, monkeypatch):
    resultats, appeles = appels
    resultats[MODELES[0]] = erreur_statut(openai.RateLimitError, 429, entetes={"retry-after": "30"})
    resultats[MODELES[1]] = "réponse"
    llm.repondre(MESSAGES)
    plus_tard = llm.time.monotonic() + 31
    monkeypatch.setattr(llm.time, "monotonic", lambda: plus_tard)
    resultats[MODELES[0]] = "de retour"
    assert llm.repondre(MESSAGES) == "de retour"


def test_cle_manquante(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(llm.LLMIndisponible):
        llm._appeler(llm.FOURNISSEURS[0], MESSAGES)
