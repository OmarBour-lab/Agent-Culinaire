"""Interface de chat Streamlit de l'Agent Culinaire."""

import streamlit as st

from src import db
from src.allergenes import LIBELLES, detecter, libelle, nettoyer_autres
from src.llm import LLMIndisponible
from src.prompts import prompt_systeme
from src.recettes import ReponseInvalide, generer, parser
from src.schemas import ListeRecettes, Recette, TexteLibre


def quantite_fr(quantite: float) -> str:
    """« 0,5 » plutôt que « 0.5 »."""
    return f"{quantite:g}".replace(".", ",")


def afficher_recette(recette: Recette, allergies: list[str]) -> None:
    st.subheader(recette.nom)
    # Double vérification par le code : alerte même si le LLM a reçu la consigne d'éviter.
    for allergie, ingredients in detecter(recette, allergies).items():
        st.error(
            f"⚠️ **Allergène détecté : {libelle(allergie)}** ({', '.join(ingredients)}). "
            "Ne préparez pas cette recette telle quelle et vérifiez toujours les étiquettes."
        )
    st.caption(
        f"🍽️ {recette.portions} portions · ⏱️ préparation {recette.temps_preparation_min} min"
        f" · 🔥 cuisson {recette.temps_cuisson_min} min · niveau {recette.difficulte}"
    )
    if recette.materiel:
        st.markdown("**Matériel :** " + ", ".join(recette.materiel))
    st.markdown("**Ingrédients**")
    st.markdown(
        "\n".join(
            # « 4 œufs » plutôt que « 4 pièce œufs »
            f"- {quantite_fr(i.quantite)} {i.nom}"
            if i.unite == "pièce"
            else f"- {quantite_fr(i.quantite)} {i.unite} {i.nom}"
            for i in recette.ingredients
        )
    )
    if recette.ingredients_manquants:
        st.warning("Ingrédients à prévoir : " + ", ".join(recette.ingredients_manquants))
    st.markdown("**Étapes**")
    st.markdown("\n".join(f"{n}. {etape}" for n, etape in enumerate(recette.etapes, 1)))
    if recette.conseils:
        st.info(recette.conseils)


def afficher(reponse, allergies: list[str]) -> None:
    if isinstance(reponse, Recette):
        afficher_recette(reponse, allergies)
    elif isinstance(reponse, ListeRecettes):
        for n, recette in enumerate(reponse.recettes):
            if n:
                st.divider()
            afficher_recette(recette, allergies)
    elif isinstance(reponse, TexteLibre):
        st.markdown(reponse.texte)


st.set_page_config(page_title="Agent Culinaire", page_icon="🍲")
st.title("🍲 Agent Culinaire")

# Contraintes (EF5) : renvoyées au modèle dans le prompt système à chaque question.
with st.sidebar:
    st.header("Mes contraintes")
    temps = st.selectbox(
        "Temps disponible",
        [None, 15, 20, 30, 45, 60, 90],
        format_func=lambda t: "Pas de limite" if t is None else f"{t} min maximum",
    )
    niveau = st.selectbox(
        "Niveau",
        [None, "debutant", "intermediaire", "confirme"],
        format_func=lambda n: {
            None: "Non précisé",
            "debutant": "Débutant",
            "intermediaire": "Intermédiaire",
            "confirme": "Confirmé",
        }[n],
    )
    materiel = st.multiselect(
        "Matériel disponible",
        ["four", "plaque de cuisson", "casserole", "poêle", "cocotte", "micro-ondes", "friteuse sans huile (air fryer)", "mixeur", "réfrigérateur"],
        placeholder="Tout le matériel",
    )
    regime = st.selectbox(
        "Régime",
        [None, "vegetarien", "vegan", "halal", "sans_gluten"],
        format_func=lambda r: {
            None: "Aucun",
            "vegetarien": "Végétarien",
            "vegan": "Végan",
            "halal": "Halal",
            "sans_gluten": "Sans gluten",
        }[r],
    )
    budget = st.number_input(
        "Budget maximum pour le repas (dirhams, 0 = pas de limite)", min_value=0, step=10
    )


CHAMPS_ALLERGIES = [f"allergie_{cle}" for cle in LIBELLES] + ["autres_allergies", "consentement"]


def tout_supprimer() -> None:
    """Décoche toutes les allergies, vide « Autres » et efface le profil enregistré."""
    for cle in LIBELLES:
        st.session_state[f"allergie_{cle}"] = False
    st.session_state.autres_allergies = ""
    st.session_state.consentement = False
    db.supprimer_profil()


# Profil d'allergies : relu une fois par session depuis SQLite (s'il a été enregistré).
if "profil_charge" not in st.session_state:
    enregistrees = db.charger_allergies() or []
    for cle in LIBELLES:
        st.session_state[f"allergie_{cle}"] = cle in enregistrees
    st.session_state.autres_allergies = ", ".join(a for a in enregistrees if a not in LIBELLES)
    st.session_state.consentement = db.charger_allergies() is not None
    st.session_state.declarer = "Oui" if enregistrees else "Non"
    st.session_state.profil_charge = True
else:
    # Garde les choix quand la zone est masquée (Streamlit oublie les champs non affichés).
    for champ in CHAMPS_ALLERGIES:
        if champ in st.session_state:
            st.session_state[champ] = st.session_state[champ]

allergies = []
with st.sidebar:
    st.header("Mes allergies")
    st.radio("Souhaitez-vous déclarer des allergies ?", ["Non", "Oui"], key="declarer", horizontal=True)
    if st.session_state.declarer == "Oui":
        colonnes = st.columns(2)
        for n, (cle, nom) in enumerate(LIBELLES.items()):
            colonnes[n % 2].checkbox(nom, key=f"allergie_{cle}")
        st.text_input(
            "Autres allergies",
            key="autres_allergies",
            max_chars=200,
            placeholder="ex. kiwi, fraise",
            help="Noms d'aliments séparés par des virgules (4 mots au maximum chacun).",
        )
        autres, refuses = nettoyer_autres(st.session_state.autres_allergies)
        if refuses:
            st.warning(
                "Non pris en compte : " + ", ".join(f"« {r} »" for r in refuses)
                + ". Indiquez seulement des noms d'aliments."
            )
        allergies = [cle for cle in LIBELLES if st.session_state[f"allergie_{cle}"]]
        allergies += [a for a in autres if a not in allergies]
        st.checkbox("J'accepte que mes allergies soient enregistrées sur cet appareil", key="consentement")
        st.caption("Sans cette case, vos allergies servent seulement pendant cette session.")
        if st.session_state.consentement:
            db.enregistrer_allergies(allergies)
        st.button("Tout supprimer", on_click=tout_supprimer, use_container_width=True)

contraintes = {
    "allergies": allergies,
    "temps_max_min": temps,
    "niveau": niveau,
    "materiel_disponible": materiel,
    "regime": regime,
    "budget": f"{budget} dirhams (MAD) maximum pour tout le repas" if budget else None,
}

# L'historique contient le JSON validé des réponses : il est renvoyé tel quel au modèle.
if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        if message["role"] == "assistant":
            afficher(parser(message["content"]), allergies)
        else:
            st.markdown(message["content"])

if question := st.chat_input("Un plat, des ingrédients, une question de cuisine…"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Je réfléchis à votre recette…"):
                reponse = generer(
                    [{"role": "system", "content": prompt_systeme(contraintes)}]
                    + st.session_state.messages,
                    allergies,
                )
        except LLMIndisponible:
            st.error(
                "Le service de recettes est momentanément indisponible. "
                "Réessayez dans quelques instants."
            )
        except ReponseInvalide:
            st.error(
                "Je n'ai pas réussi à mettre en forme la réponse. "
                "Pouvez-vous reformuler votre demande ?"
            )
        else:
            afficher(reponse, allergies)
            st.session_state.messages.append(
                {"role": "assistant", "content": reponse.model_dump_json()}
            )
