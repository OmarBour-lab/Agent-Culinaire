"""Tests du parsing et de la nouvelle tentative, sans appel réseau."""

import json

import pytest
from pydantic import ValidationError

from src import recettes
from src.schemas import ListeRecettes, Recette, TexteLibre

RECETTE = {
    "nom": "Omelette aux fines herbes",
    "portions": 2,
    "temps_preparation_min": 5,
    "temps_cuisson_min": 5,
    "difficulte": "facile",
    "materiel": ["poêle"],
    "ingredients": [
        {"nom": "œuf", "quantite": 4, "unite": "pièce"},
        {"nom": "sel", "quantite": 1, "unite": "pincée"},
    ],
    "ingredients_manquants": [],
    "etapes": ["Battre les œufs.", "Cuire à feu moyen."],
    "conseils": "",
}
MESSAGES = [{"role": "user", "content": "Une omelette ?"}]


@pytest.mark.parametrize(
    "donnees, type_attendu",
    [
        (RECETTE, Recette),
        ({"recettes": [RECETTE, RECETTE]}, ListeRecettes),
        ({"texte": "Gardez la coriandre dans un verre d'eau."}, TexteLibre),
    ],
)
def test_parser_les_trois_formats(donnees, type_attendu):
    assert isinstance(recettes.parser(json.dumps(donnees)), type_attendu)


@pytest.mark.parametrize(
    "donnees",
    [
        {"recettes": [RECETTE]},  # moins de 2 recettes
        {"recettes": [RECETTE] * 6},  # plus de 5 recettes
        {**RECETTE, "ingredients": [{"nom": "sel", "unite": "pincée"}]},  # quantité absente
        {**RECETTE, "difficulte": "très dur"},
        {k: v for k, v in RECETTE.items() if k != "etapes"},
    ],
)
def test_parser_refuse_les_formats_invalides(donnees):
    with pytest.raises(ValidationError):
        recettes.parser(json.dumps(donnees))


def test_parser_refuse_le_texte_non_json():
    with pytest.raises(ValidationError):
        recettes.parser("Voici une recette d'omelette…")


@pytest.fixture
def reponses(monkeypatch):
    """Remplace repondre : renvoie les textes donnés, dans l'ordre, et garde les appels."""
    a_renvoyer, appels = [], []

    def faux_repondre(messages):
        appels.append(messages)
        return a_renvoyer.pop(0)

    monkeypatch.setattr(recettes, "repondre", faux_repondre)
    return a_renvoyer, appels


def test_json_valide_du_premier_coup(reponses):
    a_renvoyer, appels = reponses
    a_renvoyer.append(json.dumps(RECETTE))
    assert recettes.generer(MESSAGES).nom == RECETTE["nom"]
    assert len(appels) == 1


def test_nouvelle_tentative_apres_json_invalide(reponses):
    a_renvoyer, appels = reponses
    a_renvoyer.extend(["pas du JSON", json.dumps(RECETTE)])
    assert isinstance(recettes.generer(MESSAGES), Recette)
    assert len(appels) == 2
    assert appels[1][:1] == MESSAGES  # la conversation d'origine est conservée
    assert appels[1][1] == {"role": "assistant", "content": "pas du JSON"}


def test_echec_apres_une_seule_nouvelle_tentative(reponses):
    a_renvoyer, appels = reponses
    a_renvoyer.extend(["pas du JSON", "toujours pas", json.dumps(RECETTE)])
    with pytest.raises(recettes.ReponseInvalide):
        recettes.generer(MESSAGES)
    assert len(appels) == 2


def test_pas_de_correction_sans_allergene(reponses):
    a_renvoyer, appels = reponses
    a_renvoyer.append(json.dumps(RECETTE))
    recettes.generer(MESSAGES, ["lait"])  # l'omelette ne contient pas de lait
    assert len(appels) == 1


def test_correction_automatique_si_allergene(reponses):
    a_renvoyer, appels = reponses
    sans_oeuf = {**RECETTE, "ingredients": [{"nom": "tofu soyeux", "quantite": 200, "unite": "g"}]}
    a_renvoyer.extend([json.dumps(RECETTE), json.dumps(sans_oeuf)])
    assert recettes.generer(MESSAGES, ["oeufs"]).ingredients[0].nom == "tofu soyeux"
    assert len(appels) == 2
    assert "Œufs (œuf)" in appels[1][-1]["content"]


def test_une_seule_correction_meme_si_allergene_persiste(reponses):
    a_renvoyer, appels = reponses
    a_renvoyer.extend([json.dumps(RECETTE), json.dumps(RECETTE), json.dumps(RECETTE)])
    reponse = recettes.generer(MESSAGES, ["oeufs"])
    assert len(appels) == 2
    assert recettes.allergenes_trouves(reponse, ["oeufs"]) == {"oeufs": ["œuf"]}  # l'app affiche l'alerte


def test_allergenes_trouves_dans_une_liste(reponses):
    liste = ListeRecettes(recettes=[RECETTE, RECETTE])
    assert recettes.allergenes_trouves(liste, ["oeufs"]) == {"oeufs": ["œuf", "œuf"]}
    assert recettes.allergenes_trouves(TexteLibre(texte="…"), ["oeufs"]) == {}
