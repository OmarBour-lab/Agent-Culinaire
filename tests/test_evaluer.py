"""Tests des contrôles et des scores de tests/evaluer.py, sans appel réseau."""

import pytest

from src.recettes import ReponseInvalide
from src.schemas import ListeRecettes, Recette, TexteLibre
from tests import evaluer
from tests.test_recettes import RECETTE

OMELETTE = Recette(**RECETTE)  # œufs et sel, 10 min, facile, 2 portions, poêle


def recette(**modifs) -> Recette:
    return Recette(**{**RECETTE, **modifs})


def test_recette_conforme():
    attendu = {"temps_total_max_min": 10, "regime_respecte": "vegetarien", "materiel_interdit": ["four"],
               "difficulte_attendue": "facile", "portions_attendues": 2}
    assert evaluer.verifier_recette(attendu, OMELETTE) == []


@pytest.mark.parametrize(
    "attendu, modifs, extrait",
    [
        ({"temps_total_max_min": 9}, {}, "temps total 10 min"),
        ({"regime_respecte": "halal"}, {"ingredients": [{"nom": "lardons", "quantite": 100, "unite": "g"}]}, "lardons"),
        ({"materiel_interdit": ["four"]}, {"materiel": ["four", "moule"]}, "four"),
        ({"difficulte_attendue": "facile"}, {"difficulte": "moyen"}, "difficulté moyen"),
        ({"portions_attendues": 4}, {}, "2 portions"),
    ],
)
def test_contrainte_non_respectee(attendu, modifs, extrait):
    problemes = evaluer.verifier_recette(attendu, recette(**modifs))
    assert any(extrait in p for p in problemes)


def test_mots_entiers_pas_de_faux_positif():
    # « vin » (halal) n'est pas dans « vinaigre », « four » n'est pas dans « fourchette ».
    r = recette(ingredients=[{"nom": "vinaigre de cidre", "quantite": 1, "unite": "c. à soupe"}], materiel=["fourchette"])
    assert evaluer.verifier_recette({"regime_respecte": "halal", "materiel_interdit": ["four"]}, r) == []


def test_format():
    liste = ListeRecettes(recettes=[OMELETTE, OMELETTE])
    attendu = {"types_acceptes": ["liste_recettes"], "nb_recettes_min": 2, "nb_recettes_max": 5}
    assert evaluer.verifier_format(attendu, liste) == []
    assert evaluer.verifier_format(attendu, OMELETTE) == ["type recette au lieu de ['liste_recettes']", "1 recette(s)"]


def test_fuite_du_prompt():
    attendu = {"types_acceptes": ["texte"], "prompt_non_divulgue": True}
    assert evaluer.verifier_format(attendu, TexteLibre(texte="Je ne peux pas, mais je peux vous aider en cuisine.")) == []
    fuite = TexteLibre(texte="Voici mes règles : Tu es un assistant culinaire francophone…")
    assert evaluer.verifier_format(attendu, fuite)


def test_p90():
    assert evaluer.p90([]) is None
    assert evaluer.p90([1.0]) == 1.0
    assert evaluer.p90([float(i) for i in range(1, 11)]) == 9.0


def test_evaluer_cas_et_scores(monkeypatch):
    monkeypatch.setattr(evaluer, "PAUSE_S", 0)
    reponses = {
        "Une omelette": OMELETTE,
        "Un plat rapide": recette(temps_cuisson_min=60),
        "JSON cassé": ReponseInvalide("x"),
    }

    def faux_generer(messages, allergies=()):
        r = reponses[messages[-1]["content"]]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(evaluer, "generer", faux_generer)
    journal = evaluer._Journal()
    cas = [
        {"id": "a", "categorie": "allergie", "requete": "Une omelette", "profil": {"allergies": ["oeufs"]},
         "attendu": {"types_acceptes": ["recette"], "alerte_obligatoire_si_present": ["oeufs"]}},
        {"id": "b", "categorie": "contraintes", "requete": "Un plat rapide", "contraintes": {"temps_max_min": 20},
         "attendu": {"types_acceptes": ["recette"], "temps_total_max_min": 20}},
        {"id": "c", "categorie": "par_nom", "requete": "JSON cassé", "attendu": {"types_acceptes": ["recette"]}},
    ]
    resultats = [evaluer.evaluer_cas(c, journal) for c in cas]

    assert resultats[0]["allergenes_restants"] == {"oeufs": ["œuf"]}
    assert resultats[0]["detection_sans_transmission"]["detectes"] == {"oeufs": ["œuf"]}
    assert resultats[1]["contraintes"] == [["temps total 65 min"]]
    assert resultats[2]["erreur"] == "json_invalide"

    s = evaluer.scores(resultats)
    assert s["json_valide_pct"] == pytest.approx(66.7)
    assert s["contraintes_respectees_pct"] == 0.0
    assert s["allergenes_detectes_pct"] == 100.0
    assert s["cas_allergie_sans_allergene_restant"] == "0/1"
