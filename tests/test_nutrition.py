"""Tests du calcul nutritionnel : lecture de Ciqual, poids, correspondance et calcul par portion."""

import pytest

from outils.convertir_ciqual import valeur
from src.nutrition import _correspondances, calculer, correspondance, en_grammes, table
from src.schemas import Ingredient, Recette


def ingredient(nom: str, quantite: float, unite: str) -> Ingredient:
    return Ingredient(nom=nom, quantite=quantite, unite=unite)


def recette(ingredients: list[Ingredient], portions: int = 2) -> Recette:
    return Recette(
        nom="Test", portions=portions, temps_preparation_min=5, temps_cuisson_min=5, difficulte="facile",
        materiel=[], ingredients=ingredients, ingredients_manquants=[], etapes=["Cuire."],
    )


# Omelette calculée à la main avec les valeurs Ciqual 2025 :
# œuf cru 22000 (140 kcal, 12,8 g protéines, 9,83 g lipides, 0,31 g sel pour 100 g),
# beurre doux 16400 (753 kcal, 0,63 g, 83 g, 0,035 g), sel iodé 11058 (97,8 g de sel pour 100 g).
OMELETTE = recette([ingredient("œufs", 4, "pièce"), ingredient("beurre", 10, "g"), ingredient("sel", 1, "pincée")])


@pytest.mark.parametrize(("texte", "attendu"), [
    ("-", ""), ("", ""), (None, ""), ("traces", "0"), ("< 0,5", "0"), ("1,5", "1.5"), ("255", "255.0"),
])
def test_valeurs_ciqual(texte, attendu):
    # « - » est une teneur inconnue, pas un zéro (documentation Ciqual 2025, 3.2.2).
    assert valeur(texte) == attendu


@pytest.mark.parametrize(("nom", "quantite", "unite", "grammes"), [
    ("farine", 250, "g", 250),
    ("poulet", 1.2, "kg", 1200),
    ("lait", 25, "cl", 250),
    ("huile", 2, "c. à soupe", 30),
    ("cumin", 1, "c. à café", 5),
    ("sel", 2, "pincée", 1),
    ("ail", 2, "gousses", 6),
    ("œufs", 3, "pièce", 150),
    ("œufs", 3, "pièces", 150),
    ("citron vert", 1, "pièce", 67),  # le nom le plus long l'emporte sur « citron »
    ("citron", 1, "pièce", 58),
    ("céleri", 2, "branches", 80),
])
def test_en_grammes(nom, quantite, unite, grammes):
    assert en_grammes(ingredient(nom, quantite, unite)) == pytest.approx(grammes)


def test_poids_inconnu():
    assert en_grammes(ingredient("levure", 1, "sachet")) is None  # unité inconnue
    assert en_grammes(ingredient("kiwi", 2, "pièce")) is None  # poids d'une pièce inconnu


def test_correspondances_manuelles():
    aliments, sur = correspondance("Huile")
    assert [a.code for a in aliments] == ["17001"] and sur
    assert correspondance("Œufs")[0][0].code == "22000"  # pluriel, majuscule et « œ »
    assert correspondance("fines herbes (ciboulette, persil)")[0][0].code == "11080"  # parenthèses ignorées
    assert correspondance("smen")[0][0].code == "16401"  # ingrédient marocain


def test_correspondances_manuelles_existent_dans_ciqual():
    assert set(_correspondances().values()) <= set(table())


def test_correspondance_automatique_sure():
    aliments, sur = correspondance("oignon")
    assert aliments[0].nom == "Oignon, cru" and sur
    assert correspondance("carottes")[0][0].nom == "Carotte, crue"


def test_aliment_cru_prefere_a_un_aliment_prepare():
    assert correspondance("pruneaux")[0][0].nom == "Pruneau, sans noyau, sec"  # pas « cuit »
    assert correspondance("amandes")[0][0].code == "15000"  # pas « grillée, salée »


def test_correspondance_ambigue_a_confirmer():
    aliments, sur = correspondance("agneau ou boeuf")
    assert not sur and 1 <= len(aliments) <= 3


def test_aucune_correspondance():
    assert correspondance("xyzzy") == ([], False)
    assert correspondance("(rien)") == ([], False)


def test_calcul_par_portion_fait_a_la_main():
    bilan = calculer(OMELETTE, ["22000", "16400", "11058"])
    assert bilan.par_portion["kcal"] == pytest.approx((280 + 75.3) / 2)
    assert bilan.par_portion["proteines"] == pytest.approx((25.6 + 0.063) / 2)
    assert bilan.par_portion["lipides"] == pytest.approx((19.66 + 8.3) / 2)
    assert bilan.par_portion["sel"] == pytest.approx((0.62 + 0.0035 + 0.489) / 2)
    assert bilan.fiable and bilan.non_comptes == [] and bilan.incomplets == []


def test_ingredient_non_compte_leger_reste_fiable():
    # Sel non compté : 0,5 g sur 210,5 g, moins de 10 %.
    bilan = calculer(OMELETTE, ["22000", "16400", None])
    assert bilan.non_comptes == ["sel"] and bilan.fiable


def test_ingredient_non_compte_lourd_rend_le_calcul_approximatif():
    bilan = calculer(OMELETTE, [None, "16400", "11058"])
    assert bilan.non_comptes == ["œufs"] and not bilan.fiable
    assert bilan.par_portion["kcal"] == pytest.approx(75.3 / 2)


def test_poids_inconnu_rend_le_calcul_approximatif():
    bilan = calculer(recette([ingredient("œufs", 2, "pièce"), ingredient("ingrédient inventé", 1, "pièce")]),
                     ["22000", None])
    assert bilan.non_comptes == ["ingrédient inventé"] and not bilan.fiable


def test_teneur_inconnue_signalee():
    bilan = calculer(recette([ingredient("huile d'argan", 10, "g")]), ["17900"])  # sel inconnu (« - »)
    assert bilan.incomplets == ["sel"]
    assert bilan.par_portion["lipides"] == pytest.approx(98.7 * 0.1 / 2)
