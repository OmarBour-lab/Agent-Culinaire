"""Règles fixes de sécurité alimentaire (EF10) : avertissements ajoutés par le code, jamais par le LLM.

Sources des messages (consultées le 2026-12-03) :
- Anses, « Comment garantir l'hygiène des aliments dans son réfrigérateur ? » et « Conseils d'hygiène
  dans la cuisine » (fiches reprises sur sante.fr) : 2 heures au plus avant réfrigération, 4 °C au plus
  dans la zone la plus froide, moins de 3 jours pour les plats cuisinés, mayonnaise et mousse aux œufs
  crus dans la zone la plus froide.
- Institut Pasteur, CNR des Escherichia coli, Shigella et Salmonella, « La maladie - Recommandations » :
  cuire soigneusement les volailles ; œufs crus ou peu cuits déconseillés aux personnes vulnérables ;
  préparations aux œufs sans cuisson faites au plus près du repas et gardées au froid.
"""

from src.allergenes import MOTS_CLES, _contient, normaliser
from src.schemas import Recette

SOURCE = "Anses ; Institut Pasteur (CNR Salmonella)"

VOLAILLE = [normaliser(m) for m in ["volaille", "poulet", "dinde", "canard", "pintade", "caille", "coquelet", "poularde"]]
# Pas de volaille crue à cuire : produits transformés (« bouillon de volaille ») et « œuf de caille ».
SANS_VOLAILLE_CRUE = [normaliser(m) for m in ["bouillon", "fond", "cube", "oeuf"]]
# Plats connus pour leurs œufs crus ou peu cuits, même avec un temps de cuisson (chocolat fondu…).
OEUFS_CRUS = [normaliser(m) for m in ["mousse", "tiramisu", "mayonnaise", "a la coque", "mollet", "poche"]]
VIANDES = [normaliser(m) for m in [
    "viande", "boeuf", "veau", "agneau", "mouton", "porc", "kefta", "merguez", "saucisse", "jambon", "lardon",
]]
PRODUITS_ANIMAUX = VIANDES + VOLAILLE + [
    m for cle in ("oeufs", "lait", "poissons", "crustaces", "mollusques") for m in MOTS_CLES[cle]
]

MESSAGES = {
    "volaille": "**Volaille** : cuisez-la soigneusement, jusqu'au cœur (escalopes poêlées et barbecue compris). "
    "Lavez-vous les mains et les ustensiles après avoir touché la volaille crue.",
    "oeufs_crus": "**Œufs crus ou peu cuits** : préparez ce plat au plus près du repas et gardez-le au froid, "
    "dans la zone la plus froide du réfrigérateur (4 °C au plus). Déconseillé aux bébés, aux femmes enceintes, "
    "aux personnes âgées ou malades.",
    "restes": "**Restes** : mettez-les au réfrigérateur au plus tard 2 heures après la préparation, dans une boîte "
    "fermée, à 4 °C au plus, et consommez-les en moins de 3 jours.",
}


def _trouve(mots: tuple[str, ...], expressions: list[tuple[str, ...]]) -> bool:
    return any(_contient(mots, e) for e in expressions)


def avertissements(recette: Recette) -> list[str]:
    """Messages de sécurité qui s'appliquent à la recette, dans un ordre fixe."""
    ingredients = [normaliser(i.nom) for i in recette.ingredients]
    regles = []
    if any(_trouve(m, VOLAILLE) and not _trouve(m, SANS_VOLAILLE_CRUE) for m in ingredients):
        regles.append("volaille")
    if any(_contient(m, ("oeuf",)) for m in ingredients) and (
        recette.temps_cuisson_min == 0 or _trouve(normaliser(recette.nom), OEUFS_CRUS)
    ):
        regles.append("oeufs_crus")
    if recette.temps_cuisson_min > 0 or any(_trouve(m, PRODUITS_ANIMAUX) for m in ingredients):
        regles.append("restes")
    return [MESSAGES[r] for r in regles]
