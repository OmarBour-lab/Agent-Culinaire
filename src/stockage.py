"""Données de la personne (profil, conversations, recettes) dans le localStorage de son navigateur.

Rien n'est conservé sur le serveur. L'écriture n'a lieu qu'après consentement explicite.
Les données relues peuvent avoir été modifiées dans le navigateur : elles sont validées.
"""

import json
from datetime import date
from typing import Literal

import streamlit as st
from pydantic import BaseModel, Field, ValidationError

from src.recettes import parser
from src.schemas import Recette

CLE = "agent_culinaire"
LONGUEUR_TITRE = 40


class Profil(BaseModel):
    temps: int | None = None
    niveau: str | None = None
    materiel: list[str] = []
    regime: str | None = None
    budget: int = Field(default=0, ge=0)
    declarer: bool = False
    allergies: list[str] = []
    autres_allergies: str = ""


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class Conversation(BaseModel):
    id: str
    titre: str
    date: str
    messages: list[Message]


class RecetteEnregistree(BaseModel):
    id: str
    date: str
    recette: Recette


class RepasCuisine(BaseModel):
    """Entrée du suivi nutritionnel : valeurs par portion calculées par src/nutrition.py au moment du clic.
    La recette est gardée pour pouvoir reprendre une conversation à partir d'elle."""
    id: str
    date: str
    nom: str
    recette: Recette
    par_portion: dict[str, float]
    # Portions mangées par la personne (1 pour les entrées d'avant ce champ).
    portions_mangees: float = Field(default=1, gt=0)
    incomplets: list[str] = []
    non_comptes: list[str] = []
    fiable: bool


class Donnees(BaseModel):
    version: Literal[1] = 1
    # Seul un « oui » enregistré compte : des données sans ce champ ou retirées valent « non ».
    consentement: bool = False
    profil: Profil = Profil()
    conversations: list[Conversation] = []
    recettes: list[RecetteEnregistree] = []
    repas: list[RepasCuisine] = []


def _valides(modele: type[BaseModel], elements) -> list:
    """Éléments conformes au modèle ; les autres sont ignorés un par un."""
    retenus = []
    for element in elements if isinstance(elements, list) else []:
        try:
            retenus.append(modele.model_validate(element))
        except ValidationError:
            pass
    return retenus


def _reponses_valides(conversation: Conversation) -> bool:
    """Les réponses de l'assistant doivent rester lisibles par l'affichage (même format que le LLM)."""
    try:
        for message in conversation.messages:
            if message.role == "assistant":
                parser(message.content)
    except ValidationError:
        return False
    return True


def charger(texte: str) -> Donnees:
    """Données relues du navigateur. Texte vide ou illisible : données vides."""
    try:
        brut = json.loads(texte)
    except ValueError:
        return Donnees()
    if not isinstance(brut, dict) or brut.get("version") != 1:
        return Donnees()
    try:
        profil = Profil.model_validate(brut.get("profil", {}))
    except ValidationError:
        profil = Profil()
    return Donnees(
        consentement=brut.get("consentement") is True,
        profil=profil,
        conversations=[c for c in _valides(Conversation, brut.get("conversations")) if _reponses_valides(c)],
        recettes=_valides(RecetteEnregistree, brut.get("recettes")),
        repas=_valides(RepasCuisine, brut.get("repas")),
    )


def titre(messages: list[dict]) -> str:
    """Début de la première question, sans appel au LLM."""
    question = next((m["content"] for m in messages if m["role"] == "user"), "Conversation")
    question = " ".join(question.split())
    return question if len(question) <= LONGUEUR_TITRE else question[:LONGUEUR_TITRE].rstrip() + "…"


def enregistrer_conversation(donnees: Donnees, identifiant: str, messages: list[dict]) -> None:
    """Ajoute ou met à jour la conversation, placée en tête de liste (la plus récente)."""
    conversation = Conversation(
        id=identifiant, titre=titre(messages), date=date.today().isoformat(), messages=messages
    )
    donnees.conversations = [conversation] + [c for c in donnees.conversations if c.id != identifiant]


# Composants maison (st.components.v2) : le JavaScript s'exécute dans la page, donc chaque
# navigateur a son propre localStorage. Aucun contenu de l'utilisateur n'est injecté dans ce code.
_lecture = st.components.v2.component(
    "stockage_lecture",
    js="""
export default function({ data, setStateValue }) {
  let valeur = "";
  try { valeur = localStorage.getItem(data.cle) ?? ""; } catch (e) {}  // stockage bloqué : aucune donnée
  setStateValue("valeur", valeur);
}
""",
)
_ecriture = st.components.v2.component(
    "stockage_ecriture",
    js="""
export default function({ data, setStateValue }) {
  try {
    if (data.effacer) localStorage.removeItem(data.cle);
    else if (data.valeur !== null) {
      if (localStorage.getItem(data.cle) !== data.valeur) localStorage.setItem(data.cle, data.valeur);
    } else {
      // Accord retiré : on note seulement « non » sur les données déjà là, sans rien y ajouter.
      let donnees = null;
      try { donnees = JSON.parse(localStorage.getItem(data.cle)); } catch (e) {}
      if (donnees && donnees.consentement) {
        donnees.consentement = false;
        localStorage.setItem(data.cle, JSON.stringify(donnees));
      }
    }
  } catch (e) { setStateValue("erreur", String(e)); }  // espace plein ou stockage bloqué
}
""",
)


def lire() -> None:
    """Relit le navigateur une fois par session ; arrête l'exécution tant que la réponse n'est pas arrivée."""
    etat = st.session_state
    if "donnees" in etat:
        return
    resultat = _lecture(
        key="stockage_lecture", data={"cle": CLE}, default={"valeur": None},
        on_valeur_change=lambda: None, height=0,
    )
    if resultat.valeur is None:
        st.caption("Chargement de vos données…")
        st.stop()
    etat.donnees = charger(resultat.valeur)
    etat.enregistrer = etat.donnees.consentement


def ecrire() -> None:
    """À appeler en fin d'exécution : enregistre l'état final si la personne a consenti."""
    etat = st.session_state
    effacer = etat.pop("effacer_navigateur", False)
    etat.donnees.consentement = etat.enregistrer
    resultat = _ecriture(
        key="stockage_ecriture",
        data={
            "cle": CLE,
            "effacer": effacer,
            "valeur": etat.donnees.model_dump_json() if etat.enregistrer and not effacer else None,
        },
        default={"erreur": None}, on_erreur_change=lambda: None, height=0,
    )
    if resultat.erreur:
        st.sidebar.warning(
            "Vos données n'ont pas pu être enregistrées dans ce navigateur (espace plein ou stockage bloqué)."
        )
