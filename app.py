"""Interface de chat Streamlit de l'Agent Culinaire."""

import streamlit as st

from src.llm import LLMIndisponible
from src.prompts import prompt_systeme
from src.recettes import ReponseInvalide, generer, parser
from src.schemas import ListeRecettes, Recette, TexteLibre


def quantite_fr(quantite: float) -> str:
    """« 0,5 » plutôt que « 0.5 »."""
    return f"{quantite:g}".replace(".", ",")


def afficher_recette(recette: Recette) -> None:
    st.subheader(recette.nom)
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


def afficher(reponse) -> None:
    if isinstance(reponse, Recette):
        afficher_recette(reponse)
    elif isinstance(reponse, ListeRecettes):
        for n, recette in enumerate(reponse.recettes):
            if n:
                st.divider()
            afficher_recette(recette)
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

contraintes = {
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
            afficher(parser(message["content"]))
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
                    + st.session_state.messages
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
            afficher(reponse)
            st.session_state.messages.append(
                {"role": "assistant", "content": reponse.model_dump_json()}
            )
