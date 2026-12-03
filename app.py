"""Interface Streamlit de l'Agent Culinaire : discussion, préférences et recettes enregistrées."""

from datetime import date
from uuid import uuid4

import streamlit as st

from src import stockage
from src.allergenes import LIBELLES, detecter, libelle, nettoyer_autres
from src.llm import LLMIndisponible
from src.prompts import prompt_systeme
from src.recettes import ReponseInvalide, generer, parser
from src.schemas import ListeRecettes, Recette, TexteLibre

TEMPS = [None, 15, 20, 30, 45, 60, 90]
NIVEAUX = {None: "Non précisé", "debutant": "Débutant", "intermediaire": "Intermédiaire", "confirme": "Confirmé"}
MATERIEL = ["four", "plaque de cuisson", "casserole", "poêle", "cocotte", "micro-ondes", "friteuse sans huile (air fryer)", "mixeur", "réfrigérateur"]
REGIMES = {None: "Aucun", "vegetarien": "Végétarien", "vegan": "Végan", "halal": "Halal", "sans_gluten": "Sans gluten"}


def quantite_fr(quantite: float) -> str:
    """« 0,5 » plutôt que « 0.5 »."""
    return f"{quantite:g}".replace(".", ",")


def date_fr(iso: str) -> str:
    """« 02/12/2026 » plutôt que « 2026-12-02 »."""
    return "/".join(reversed(iso.split("-")))


def enregistrer_recette(recette: Recette) -> None:
    st.session_state.donnees.recettes.insert(
        0, stockage.RecetteEnregistree(id=uuid4().hex, date=date.today().isoformat(), recette=recette)
    )


def afficher_recette(recette: Recette, allergies: list[str], cle: str | None = None) -> None:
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
    # Bouton seulement dans la discussion (pas pour une recette déjà enregistrée qu'on relit).
    if cle is not None:
        deja = any(r.recette == recette for r in st.session_state.donnees.recettes)
        st.button(
            "✅ Recette enregistrée" if deja else "💾 Enregistrer cette recette",
            key=cle, disabled=deja, on_click=enregistrer_recette, args=(recette,),
        )


def afficher(reponse, allergies: list[str], cle: str) -> None:
    if isinstance(reponse, Recette):
        afficher_recette(reponse, allergies, cle)
    elif isinstance(reponse, ListeRecettes):
        for n, recette in enumerate(reponse.recettes):
            if n:
                st.divider()
            afficher_recette(recette, allergies, f"{cle}_{n}")
    elif isinstance(reponse, TexteLibre):
        st.markdown(reponse.texte)


def profil_valide(profil: stockage.Profil) -> stockage.Profil:
    """Le profil relu du navigateur peut avoir été modifié : on ne garde que les choix proposés."""
    return profil.model_copy(update={
        "temps": profil.temps if profil.temps in TEMPS else None,
        "niveau": profil.niveau if profil.niveau in NIVEAUX else None,
        "materiel": [m for m in profil.materiel if m in MATERIEL],
        "regime": profil.regime if profil.regime in REGIMES else None,
        "allergies": [a for a in profil.allergies if a in LIBELLES],
    })


def allergies_actives(profil: stockage.Profil) -> list[str]:
    """Les 14 cochées, puis le champ « Autres » filtré contre l'injection de prompt."""
    if not profil.declarer:
        return []
    autres, _ = nettoyer_autres(profil.autres_allergies)
    return profil.allergies + [a for a in autres if a not in profil.allergies]


def resume(profil: stockage.Profil) -> str:
    """Résumé court des préférences, affiché sous le lien de la barre latérale."""
    parties = []
    if profil.regime:
        parties.append(REGIMES[profil.regime])
    if profil.temps:
        parties.append(f"{profil.temps} min")
    if profil.niveau:
        parties.append(NIVEAUX[profil.niveau])
    if profil.budget:
        parties.append(f"{profil.budget} MAD")
    if n := len(allergies_actives(profil)):
        parties.append(f"{n} allergie{'s' if n > 1 else ''}")
    return " · ".join(parties) or "Aucune préférence"


def discussion() -> None:
    st.title("🍲 Agent Culinaire")
    etat = st.session_state
    profil = etat.donnees.profil
    allergies = allergies_actives(profil)
    # Contraintes (EF5) : renvoyées au modèle dans le prompt système à chaque question.
    contraintes = {
        "allergies": allergies,
        "temps_max_min": profil.temps,
        "niveau": profil.niveau,
        "materiel_disponible": profil.materiel,
        "regime": profil.regime,
        "budget": f"{profil.budget} dirhams (MAD) maximum pour tout le repas" if profil.budget else None,
    }

    # L'historique contient le JSON validé des réponses : il est renvoyé tel quel au modèle.
    for n, message in enumerate(etat.messages):
        with st.chat_message(message["role"]):
            if message["role"] == "assistant":
                afficher(parser(message["content"]), allergies, f"enregistrer_{n}")
            else:
                st.markdown(message["content"])

    if question := st.chat_input("Un plat, des ingrédients, une question de cuisine…"):
        if etat.conversation_id is None:
            etat.conversation_id = uuid4().hex
        etat.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        with st.chat_message("assistant"):
            try:
                with st.spinner("Je réfléchis à votre recette…"):
                    reponse = generer(
                        [{"role": "system", "content": prompt_systeme(contraintes)}] + etat.messages,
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
                afficher(reponse, allergies, f"enregistrer_{len(etat.messages)}")
                etat.messages.append({"role": "assistant", "content": reponse.model_dump_json()})
        stockage.enregistrer_conversation(etat.donnees, etat.conversation_id, etat.messages)


def tout_supprimer() -> None:
    """Efface le navigateur et remet profil, conversations et recettes à zéro."""
    etat = st.session_state
    etat.donnees = stockage.Donnees()
    etat.enregistrer = False
    etat.effacer_navigateur = True
    etat.messages = []
    etat.conversation_id = None
    for cle in [c for c in etat if str(c).startswith("pref_")]:
        del etat[cle]


def preferences() -> None:
    st.title("⚙️ Mes préférences")
    etat = st.session_state
    profil = etat.donnees.profil

    # Les champs sont remplis depuis le profil à chaque arrivée sur la page (Streamlit
    # oublie les champs des pages non affichées), puis le profil est mis à jour depuis eux.
    def initialiser(cle: str, valeur) -> None:
        if cle not in etat:
            etat[cle] = valeur

    st.header("Mes contraintes")
    initialiser("pref_temps", profil.temps)
    st.selectbox(
        "Temps disponible", TEMPS, key="pref_temps",
        format_func=lambda t: "Pas de limite" if t is None else f"{t} min maximum",
    )
    initialiser("pref_niveau", profil.niveau)
    st.selectbox("Niveau", list(NIVEAUX), key="pref_niveau", format_func=NIVEAUX.get)
    initialiser("pref_materiel", profil.materiel)
    st.multiselect("Matériel disponible", MATERIEL, key="pref_materiel", placeholder="Tout le matériel")
    initialiser("pref_regime", profil.regime)
    st.selectbox("Régime", list(REGIMES), key="pref_regime", format_func=REGIMES.get)
    initialiser("pref_budget", profil.budget)
    st.number_input(
        "Budget maximum pour le repas (dirhams, 0 = pas de limite)", min_value=0, step=10, key="pref_budget"
    )

    st.header("Mes allergies")
    initialiser("pref_declarer", "Oui" if profil.declarer else "Non")
    st.radio("Souhaitez-vous déclarer des allergies ?", ["Non", "Oui"], key="pref_declarer", horizontal=True)
    # Sur « Non », les choix précédents sont gardés dans le profil mais ne sont pas utilisés.
    allergies, autres_texte = profil.allergies, profil.autres_allergies
    if etat.pref_declarer == "Oui":
        colonnes = st.columns(2)
        for n, (cle, nom) in enumerate(LIBELLES.items()):
            initialiser(f"pref_allergie_{cle}", cle in profil.allergies)
            colonnes[n % 2].checkbox(nom, key=f"pref_allergie_{cle}")
        initialiser("pref_autres", profil.autres_allergies)
        st.text_input(
            "Autres allergies",
            key="pref_autres",
            max_chars=200,
            placeholder="ex. kiwi, fraise",
            help="Noms d'aliments séparés par des virgules (4 mots au maximum chacun).",
        )
        _, refuses = nettoyer_autres(etat.pref_autres)
        if refuses:
            st.warning(
                "Non pris en compte : " + ", ".join(f"« {r} »" for r in refuses)
                + ". Indiquez seulement des noms d'aliments."
            )
        allergies = [cle for cle in LIBELLES if etat[f"pref_allergie_{cle}"]]
        autres_texte = etat.pref_autres

    etat.donnees.profil = stockage.Profil(
        temps=etat.pref_temps,
        niveau=etat.pref_niveau,
        materiel=etat.pref_materiel,
        regime=etat.pref_regime,
        budget=etat.pref_budget,
        declarer=etat.pref_declarer == "Oui",
        allergies=allergies,
        autres_allergies=autres_texte,
    )

    st.header("Mes données")
    initialiser("pref_enregistrer", etat.enregistrer)
    st.checkbox(
        "J'accepte que mon profil, mes conversations et mes recettes soient enregistrés dans ce navigateur",
        key="pref_enregistrer",
    )
    etat.enregistrer = etat.pref_enregistrer
    st.caption(
        "Les données restent sur cet appareil, rien n'est conservé sur le serveur. "
        "Sans cette case, elles servent seulement pendant cette visite."
    )
    with st.popover("Supprimer toutes mes données"):
        st.warning("Profil, conversations et recettes enregistrées seront effacés de ce navigateur.")
        st.button("Oui, tout supprimer", on_click=tout_supprimer, type="primary")


@st.dialog("Recette enregistrée", width="large")
def voir_recette(identifiant: str) -> None:
    etat = st.session_state
    enregistree = next(r for r in etat.donnees.recettes if r.id == identifiant)
    # Alertes recalculées avec les allergies actuelles.
    afficher_recette(enregistree.recette, allergies_actives(etat.donnees.profil))
    if st.button("🗑 Supprimer cette recette"):
        etat.donnees.recettes = [r for r in etat.donnees.recettes if r.id != identifiant]
        st.rerun()


def mes_recettes() -> None:
    st.title("📖 Mes recettes")
    recettes = st.session_state.donnees.recettes
    if not recettes:
        st.info("Aucune recette enregistrée. Utilisez « Enregistrer cette recette » sous une recette de la discussion.")
    for r in recettes:
        if st.button(f"{r.recette.nom} · {date_fr(r.date)}", key=f"voir_{r.id}", use_container_width=True):
            voir_recette(r.id)


def consentement_repondu() -> None:
    st.session_state.consentement_repondu = True


# Fermer la fenêtre (croix ou Échap) revient à « Pas maintenant ».
@st.dialog("Mes données", on_dismiss=consentement_repondu)
def demander_consentement() -> None:
    st.markdown("J'accepte que mon profil, mes conversations et mes recettes soient enregistrés dans ce navigateur.")
    st.caption(
        "Les données restent sur cet appareil, rien n'est conservé sur le serveur. "
        "Sans votre accord, elles servent seulement pendant cette visite."
    )
    accepter, plus_tard = st.columns(2)
    if accepter.button("J'accepte", type="primary", use_container_width=True):
        consentement_repondu()
        st.session_state.enregistrer = True
        # La case de la page Préférences sera recochée depuis ce choix.
        st.session_state.pop("pref_enregistrer", None)
        st.rerun()
    if plus_tard.button("Pas maintenant", use_container_width=True):
        consentement_repondu()
        st.rerun()


def supprimer_conversation(identifiant: str) -> None:
    etat = st.session_state
    etat.donnees.conversations = [c for c in etat.donnees.conversations if c.id != identifiant]
    if etat.conversation_id == identifiant:
        etat.messages = []
        etat.conversation_id = None


st.set_page_config(page_title="Agent Culinaire", page_icon="🍲")
page_discussion = st.Page(discussion, title="Discussion", icon="💬", default=True)
page_preferences = st.Page(preferences, title="Mes préférences", icon="⚙️", url_path="preferences")
page_recettes = st.Page(mes_recettes, title="Mes recettes", icon="📖", url_path="recettes")
# Déclarée avant la lecture du navigateur pour qu'un lien direct vers une page fonctionne.
page = st.navigation([page_discussion, page_preferences, page_recettes], position="hidden")

stockage.lire()
etat = st.session_state
etat.donnees.profil = profil_valide(etat.donnees.profil)
if "messages" not in etat:
    etat.messages = []
    etat.conversation_id = None
# Sans accord, la question revient à chaque ouverture ou rechargement de la page (une fois par session).
# Rappelée à chaque exécution tant qu'il n'y a pas de réponse, sinon Streamlit referme la fenêtre.
if not etat.enregistrer and not etat.get("consentement_repondu"):
    demander_consentement()

# Avertissement permanent (projet.md, section 2), en haut de chaque page.
st.caption("⚕️ Cet outil ne remplace pas un avis médical ou diététique.")
page.run()

# Barre latérale après la page : elle montre l'état à jour (nouvelle conversation, profil modifié).
with st.sidebar:
    if st.button("➕ Nouvelle conversation", use_container_width=True):
        etat.messages = []
        etat.conversation_id = None
        st.switch_page(page_discussion)
    st.caption("Mes conversations")
    with st.container(height=400):
        if not etat.donnees.conversations:
            st.caption("Aucune conversation pour l'instant.")
        for c in etat.donnees.conversations:
            gauche, droite = st.columns([4, 1])
            if gauche.button(
                c.titre, key=f"conversation_{c.id}", help=f"Dernier échange le {date_fr(c.date)}",
                type="primary" if c.id == etat.conversation_id else "secondary", use_container_width=True,
            ):
                etat.messages = [m.model_dump() for m in c.messages]
                etat.conversation_id = c.id
                st.switch_page(page_discussion)
            droite.button(
                ":material/delete:", key=f"supprimer_{c.id}", help="Supprimer cette conversation", type="tertiary",
                on_click=supprimer_conversation, args=(c.id,),
            )
    st.page_link(page_recettes, label=f"Mes recettes ({len(etat.donnees.recettes)})", icon="📖")
    st.page_link(page_preferences, label="Mes préférences", icon="⚙️")
    st.caption(resume(etat.donnees.profil))

stockage.ecrire()
