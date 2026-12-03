"""Interface Streamlit de l'Agent Culinaire : discussion, préférences et recettes enregistrées."""

import logging
from datetime import date
from uuid import uuid4

import streamlit as st

from src import nutrition, securite, stockage
from src.allergenes import LIBELLES, detecter, libelle, nettoyer_autres
from src.llm import LLMIndisponible
from src.prompts import prompt_systeme
from src.recettes import ReponseInvalide, generer, parser
from src.schemas import ListeRecettes, Recette, TexteLibre

# Journal du serveur : modèle qui a répondu, échecs et mises de côté (src.llm).
# app.py est relu à chaque interaction : le gestionnaire n'est ajouté qu'une fois.
_journal_llm = logging.getLogger("src.llm")
if not _journal_llm.handlers:
    _gestionnaire = logging.StreamHandler()
    _gestionnaire.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    _journal_llm.addHandler(_gestionnaire)
    _journal_llm.setLevel(logging.INFO)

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


def nombre_fr(valeur: float, decimales: int) -> str:
    """« 12,8 » plutôt que « 12.8 »."""
    return f"{valeur:.{decimales}f}".replace(".", ",")


def tableau_nutrition(par_portion: dict[str, float], incomplets: list[str], entete: str = "Par portion") -> str:
    """Tableau Markdown (par portion par défaut) ; « au moins » quand une teneur manque dans Ciqual."""
    lignes = [f"| {entete} | |", "|---|---|"]
    for cle, libelle_nutriment in nutrition.NUTRIMENTS.items():
        if cle in par_portion:
            valeur = nombre_fr(par_portion[cle], 0 if cle == "kcal" else 2 if cle == "sel" else 1)
            lignes.append(f"| {libelle_nutriment} | {'au moins ' if cle in incomplets else ''}{valeur} |")
    return "\n".join(lignes)


@st.dialog("J'ai cuisiné cette recette", width="large")
def cuisiner(recette: Recette) -> None:
    """Calcul par le code (Ciqual), après confirmation des correspondances ambiguës (EF12)."""
    st.markdown(f"**{recette.nom}** · {recette.portions} portions")
    st.caption("Aliments de la table Ciqual retenus pour le calcul. Vérifiez ceux qui sont à confirmer.")
    codes = []
    for n, ingredient in enumerate(recette.ingredients):
        grammes = nutrition.en_grammes(ingredient)
        aliments, sur = nutrition.correspondance(ingredient.nom)
        poids = "poids inconnu" if grammes is None else f"{nombre_fr(grammes, 0 if grammes >= 10 else 1)} g"
        if grammes is None or not aliments:
            st.markdown(f"- {ingredient.nom} ({poids}) : **non compté**")
            codes.append(None)
        elif sur:
            st.markdown(f"- {ingredient.nom} ({poids}) → {aliments[0].nom}")
            codes.append(aliments[0].code)
        else:
            codes.append(st.selectbox(
                f"{ingredient.nom} ({poids}) : à confirmer",
                [a.code for a in aliments] + [None],
                format_func=lambda code: nutrition.table()[code].nom if code else "Ne pas compter",
                key=f"ciqual_{recette.nom}_{n}",
            ))
    bilan = nutrition.calculer(recette, codes)
    st.markdown(tableau_nutrition(bilan.par_portion, bilan.incomplets))
    if bilan.fiable:
        st.success("Calcul fiable : tous les ingrédients importants sont comptés.")
    else:
        st.warning("Calcul approximatif : des ingrédients importants ne sont pas comptés.")
    if bilan.non_comptes:
        st.caption("Non comptés : " + ", ".join(bilan.non_comptes))
    if bilan.incomplets:
        st.caption("« au moins » : teneur inconnue dans Ciqual pour un ingrédient.")
    st.caption(
        f"Source : {nutrition.SOURCE}. Ingrédients comptés crus, sans les pertes à la cuisson ; "
        "poids des pièces et des cuillères estimés. Cet outil ne remplace pas un avis médical ou diététique."
    )
    mangees = st.number_input(
        "Portions mangées", min_value=0.5, max_value=float(recette.portions), value=1.0, step=0.5,
        key=f"mangees_{recette.nom}",
    )
    if st.button("Enregistrer dans mon suivi", type="primary"):
        st.session_state.donnees.repas.insert(0, stockage.RepasCuisine(
            id=uuid4().hex, date=date.today().isoformat(), nom=recette.nom, recette=recette,
            portions_mangees=mangees, **bilan.model_dump(),
        ))
        st.rerun()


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
    # Règles fixes du code (EF10), pas du LLM.
    if avertissements := securite.avertissements(recette):
        st.warning(
            "🛡️ **Sécurité alimentaire**\n\n" + "\n".join(f"- {a}" for a in avertissements)
            + f"\n\nSource : {securite.SOURCE}."
        )
    if recette.conseils:
        st.info(recette.conseils)
    # Bouton seulement dans la discussion (pas pour une recette déjà enregistrée qu'on relit).
    if cle is not None:
        deja = any(r.recette == recette for r in st.session_state.donnees.recettes)
        gauche, droite = st.columns(2)
        gauche.button(
            "✅ Recette enregistrée" if deja else "💾 Enregistrer cette recette",
            key=cle, disabled=deja, on_click=enregistrer_recette, args=(recette,),
        )
        if droite.button("🍳 J'ai cuisiné cette recette", key=f"cuisine_{cle}"):
            cuisiner(recette)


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
    # Export (EF23) : tout ce que l'application connaît de la personne, avec ou sans consentement.
    st.download_button(
        "📥 Télécharger mes données (JSON)",
        data=etat.donnees.model_copy(update={"consentement": etat.enregistrer}).model_dump_json(indent=2),
        file_name=f"agent_culinaire_donnees_{date.today().isoformat()}.json",
        mime="application/json",
    )
    with st.popover("Supprimer toutes mes données"):
        st.warning("Profil, conversations, recettes enregistrées et suivi nutritionnel seront effacés de ce navigateur.")
        st.button("Oui, tout supprimer", on_click=tout_supprimer, type="primary")


def reprendre(recette: Recette) -> None:
    """Nouvelle conversation qui commence par cette recette : le modèle la reçoit dans l'historique,
    on peut donc demander un changement d'ingrédient ou une recette proche."""
    etat = st.session_state
    etat.messages = [
        # Message court : il sert aussi de titre à la conversation (40 caractères).
        {"role": "user", "content": f"Reprise : {recette.nom}"},
        {"role": "assistant", "content": recette.model_dump_json()},
    ]
    # Enregistrée dans la liste seulement à la première question, comme une nouvelle conversation.
    etat.conversation_id = None
    st.switch_page(page_discussion)


@st.dialog("Recette enregistrée", width="large")
def voir_recette(identifiant: str) -> None:
    etat = st.session_state
    enregistree = next(r for r in etat.donnees.recettes if r.id == identifiant)
    # Alertes recalculées avec les allergies actuelles.
    afficher_recette(enregistree.recette, allergies_actives(etat.donnees.profil))
    if st.button("💬 Nouvelle conversation avec cette recette", type="primary"):
        reprendre(enregistree.recette)
    if st.button("🗑 Supprimer cette recette"):
        etat.donnees.recettes = [r for r in etat.donnees.recettes if r.id != identifiant]
        st.rerun()


def changer_portions(identifiant: str) -> None:
    repas = next(r for r in st.session_state.donnees.repas if r.id == identifiant)
    repas.portions_mangees = st.session_state[f"mangees_{identifiant}"]


def supprimer_repas(identifiant: str) -> None:
    etat = st.session_state
    etat.donnees.repas = [r for r in etat.donnees.repas if r.id != identifiant]


def mes_recettes() -> None:
    st.title("📖 Mes recettes")
    recettes = st.session_state.donnees.recettes
    if not recettes:
        st.info("Aucune recette enregistrée. Utilisez « Enregistrer cette recette » sous une recette de la discussion.")
    for r in recettes:
        if st.button(f"{r.recette.nom} · {date_fr(r.date)}", key=f"voir_{r.id}", use_container_width=True):
            voir_recette(r.id)

    repas = st.session_state.donnees.repas
    if repas:
        st.header("🥗 Mon suivi nutritionnel")
        for r in repas:
            # Valeurs consommées : valeurs par portion figées à l'enregistrement x portions mangées.
            consomme = {cle: valeur * r.portions_mangees for cle, valeur in r.par_portion.items()}
            portions = f"{quantite_fr(r.portions_mangees)} portion{'s' if r.portions_mangees >= 2 else ''}"
            with st.expander(
                f"{date_fr(r.date)} · {r.nom} · {portions} · {'au moins ' if 'kcal' in r.incomplets else ''}"
                f"{nombre_fr(consomme.get('kcal', 0), 0)} kcal"
                + ("" if r.fiable else " (approximatif)"),
                key=f"suivi_{r.id}",  # reste ouverte quand le titre change avec la portion
            ):
                st.markdown(tableau_nutrition(consomme, r.incomplets, f"Pour {portions}"))
                if r.non_comptes:
                    st.caption("Non comptés : " + ", ".join(r.non_comptes))
                st.number_input(
                    "Portions mangées", min_value=0.5, max_value=float(r.recette.portions),
                    value=float(r.portions_mangees), step=0.5, key=f"mangees_{r.id}",
                    on_change=changer_portions, args=(r.id,),
                )
                if st.button("💬 Nouvelle conversation avec cette recette", key=f"reprendre_{r.id}"):
                    reprendre(r.recette)
                st.button("🗑 Supprimer cette entrée", key=f"supprimer_repas_{r.id}", on_click=supprimer_repas, args=(r.id,))
        st.caption(f"Source : {nutrition.SOURCE}.")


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
