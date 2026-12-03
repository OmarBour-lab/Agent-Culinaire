"""Tests des règles fixes de sécurité alimentaire (EF10)."""

from src.schemas import Recette
from src.securite import MESSAGES, avertissements


def recette(nom: str, ingredients: list[str], cuisson: int) -> Recette:
    return Recette(
        nom=nom, portions=4, temps_preparation_min=10, temps_cuisson_min=cuisson, difficulte="facile",
        materiel=[], ingredients=[{"nom": i, "quantite": 1, "unite": "pièce"} for i in ingredients],
        ingredients_manquants=[], etapes=["Préparer."], conseils="",
    )


def regles(r: Recette) -> list[str]:
    textes = avertissements(r)
    return [cle for cle, message in MESSAGES.items() if message in textes]


def test_volaille():
    assert regles(recette("Tajine", ["Cuisses de poulet", "oignon"], 60)) == ["volaille", "restes"]
    assert regles(recette("Rôti", ["filet de dinde"], 40)) == ["volaille", "restes"]
    assert regles(recette("Magret", ["magret de canard"], 15)) == ["volaille", "restes"]


def test_volaille_deja_transformee_ou_oeuf_de_caille():
    assert "volaille" not in regles(recette("Soupe", ["bouillon de volaille", "carottes"], 20))
    assert "volaille" not in regles(recette("Soupe", ["cube de bouillon de poulet"], 20))
    assert "volaille" not in regles(recette("Salade", ["œufs de caille"], 5))
    assert "volaille" not in regles(recette("Salade", ["poulette"], 0))  # mot entier seulement


def test_oeufs_crus():
    assert "oeufs_crus" in regles(recette("Tiramisu", ["œufs", "mascarpone", "café"], 0))
    # Chocolat fondu : temps de cuisson, mais œufs crus.
    assert "oeufs_crus" in regles(recette("Mousse au chocolat", ["chocolat noir", "oeufs"], 5))
    assert "oeufs_crus" in regles(recette("Mayonnaise maison", ["jaune d'œuf", "huile"], 0))
    assert "oeufs_crus" in regles(recette("Œufs à la coque", ["œufs"], 3))


def test_oeufs_cuits():
    assert "oeufs_crus" not in regles(recette("Gâteau au yaourt", ["œufs", "farine", "yaourt"], 30))
    assert "oeufs_crus" not in regles(recette("Omelette", ["œufs"], 5))
    assert "oeufs_crus" not in regles(recette("Salade de fruits", ["pommes", "kiwis"], 0))


def test_restes():
    assert regles(recette("Lentilles", ["lentilles", "carotte"], 30)) == ["restes"]
    assert regles(recette("Salade au thon", ["thon", "tomates"], 0)) == ["restes"]
    assert regles(recette("Salade de fruits", ["pommes", "kiwis", "orange"], 0)) == []
