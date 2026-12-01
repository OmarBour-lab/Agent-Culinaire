"""Interface de chat Streamlit de l'Agent Culinaire."""

import streamlit as st

from src.llm import LLMIndisponible, repondre
from src.prompts import SYSTEM_PROMPT

st.set_page_config(page_title="Agent Culinaire", page_icon="🍲")
st.title("🍲 Agent Culinaire")

if "messages" not in st.session_state:
    st.session_state.messages = []

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

if question := st.chat_input("Un plat, des ingrédients, une question de cuisine…"):
    st.session_state.messages.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        try:
            with st.spinner("Je réfléchis à votre recette…"):
                reponse = repondre(
                    [{"role": "system", "content": SYSTEM_PROMPT}] + st.session_state.messages
                )
        except LLMIndisponible:
            st.error(
                "Le service de recettes est momentanément indisponible. "
                "Réessayez dans quelques instants."
            )
        else:
            st.markdown(reponse)
            st.session_state.messages.append({"role": "assistant", "content": reponse})
