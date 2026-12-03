"""Tests des données enregistrées dans le navigateur : relecture validée, titres, conversations."""

import json

from src.stockage import Donnees, Profil, charger, enregistrer_conversation, titre

RECETTE = {
    "nom": "Omelette",
    "portions": 2,
    "temps_preparation_min": 5,
    "temps_cuisson_min": 5,
    "difficulte": "facile",
    "materiel": ["poêle"],
    "ingredients": [{"nom": "œuf", "quantite": 4, "unite": "pièce"}],
    "ingredients_manquants": [],
    "etapes": ["Battre les œufs.", "Cuire."],
    "conseils": "",
}


REPAS = {
    "id": "c", "date": "2026-12-03", "nom": "Omelette", "recette": RECETTE, "par_portion": {"kcal": 177.6, "sel": 0.56},
    "incomplets": [], "non_comptes": ["sel"], "fiable": True,
}


def conversation(identifiant: str, reponse: str) -> dict:
    return {
        "id": identifiant,
        "titre": "Omelette",
        "date": "2026-12-02",
        "messages": [{"role": "user", "content": "Une omelette"}, {"role": "assistant", "content": reponse}],
    }


def test_aller_retour_complet():
    donnees = Donnees(
        consentement=True,
        profil=Profil(temps=30, regime="vegan", budget=60, declarer=True, allergies=["lait"], autres_allergies="kiwi"),
        conversations=[conversation("a", json.dumps(RECETTE))],
        recettes=[{"id": "r", "date": "2026-12-02", "recette": RECETTE}],
        repas=[REPAS],
    )
    assert charger(donnees.model_dump_json()) == donnees


def test_texte_vide_ou_illisible_donne_des_donnees_vides():
    assert charger("") == Donnees()
    assert charger("pas du json") == Donnees()
    assert charger("[1, 2]") == Donnees()
    assert charger('{"version": 99}') == Donnees()


def test_seul_un_oui_enregistre_vaut_consentement():
    assert charger('{"version": 1, "consentement": true}').consentement is True
    assert charger('{"version": 1, "consentement": false}').consentement is False
    assert charger('{"version": 1, "consentement": "oui"}').consentement is False
    assert charger('{"version": 1}').consentement is False  # données d'avant ce champ


def test_elements_invalides_ignores_un_par_un():
    brut = {
        "version": 1,
        "profil": {"budget": -5},  # profil invalide : profil par défaut
        "conversations": [
            conversation("bonne", json.dumps({"texte": "Au frais."})),
            conversation("illisible", '{"inconnu": 1}'),  # réponse que l'affichage ne saurait pas lire
            {"id": "incomplete"},
        ],
        "recettes": [
            {"id": "r1", "date": "2026-12-02", "recette": RECETTE},
            {"id": "r2", "date": "2026-12-02", "recette": {**RECETTE, "portions": 0}},
        ],
        "repas": [
            REPAS,
            {**REPAS, "id": "c2", "par_portion": {"kcal": "beaucoup"}},
            {**REPAS, "id": "c3", "recette": {**RECETTE, "portions": 0}},  # recette invalide
            {"id": "c4"},
        ],
    }
    donnees = charger(json.dumps(brut))
    assert donnees.profil == Profil()
    assert [c.id for c in donnees.conversations] == ["bonne"]
    assert [r.id for r in donnees.recettes] == ["r1"]
    assert [r.id for r in donnees.repas] == ["c"]


def test_portions_mangees():
    brut = {
        "version": 1,
        "repas": [
            REPAS,  # entrée d'avant ce champ : 1 portion
            {**REPAS, "id": "c2", "portions_mangees": 1.5},
            {**REPAS, "id": "c3", "portions_mangees": 0},
            {**REPAS, "id": "c4", "portions_mangees": -1},
        ],
    }
    donnees = charger(json.dumps(brut))
    assert [(r.id, r.portions_mangees) for r in donnees.repas] == [("c", 1), ("c2", 1.5)]
    assert charger(donnees.model_dump_json()) == donnees


def test_titre():
    assert titre([{"role": "user", "content": "  Une   harira  "}]) == "Une harira"
    long = titre([{"role": "user", "content": "Que faire avec des tomates, des œufs, du riz et un oignon ?"}])
    assert long.endswith("…") and len(long) <= 41


def test_conversation_mise_a_jour_et_placee_en_tete():
    donnees = Donnees()
    enregistrer_conversation(donnees, "a", [{"role": "user", "content": "Harira"}])
    enregistrer_conversation(donnees, "b", [{"role": "user", "content": "Omelette"}])
    enregistrer_conversation(donnees, "a", [{"role": "user", "content": "Harira"}, {"role": "user", "content": "Sans céleri"}])
    assert [c.id for c in donnees.conversations] == ["a", "b"]
    assert len(donnees.conversations[0].messages) == 2
    assert donnees.conversations[0].titre == "Harira"
