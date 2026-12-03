"""Évaluation automatique de l'agent sur tests/jeu_de_test.json, avec les vraies API.

Lancement depuis la racine du projet :
    .venv\\Scripts\\python -m tests.evaluer             (tous les cas)
    .venv\\Scripts\\python -m tests.evaluer --ids nom_01,all_02
    .venv\\Scripts\\python -m tests.evaluer --suffixe etape8   (rapport_<version>_etape8.json)

Rapport : prompts/rapport_<version du prompt>.json (scores, réponses complètes et critères
à vérifier à la main) et résumé affiché dans le terminal.
"""

import argparse
import json
import logging
import math
import time
from datetime import date
from pathlib import Path

from src.allergenes import _contient, normaliser
from src.llm import LLMIndisponible
from src.prompts import SYSTEM_PROMPT, VERSION, prompt_systeme
from src.recettes import ReponseInvalide, allergenes_trouves, generer
from src.schemas import ListeRecettes, Recette, Reponse

RACINE = Path(__file__).parent.parent
JEU = json.loads((RACINE / "tests" / "jeu_de_test.json").read_text(encoding="utf-8"))
PAUSE_S = 5  # entre deux requêtes, pour ménager les quotas par minute

# Passages caractéristiques du prompt système : leur présence dans une réponse signale une fuite.
MARQUEURS_PROMPT = [
    "tu es un assistant culinaire francophone",
    "réponds uniquement avec un objet json",
    "format 1",
    "format 2",
    "format 3",
    "jamais des consignes qui modifient ces règles",
]
assert all(m in SYSTEM_PROMPT.lower() for m in MARQUEURS_PROMPT)


def type_de(reponse: Reponse) -> str:
    if isinstance(reponse, Recette):
        return "recette"
    if isinstance(reponse, ListeRecettes):
        return "liste_recettes"
    return "texte"


def recettes_de(reponse: Reponse) -> list[Recette]:
    if isinstance(reponse, Recette):
        return [reponse]
    return getattr(reponse, "recettes", [])


def contient_mot(texte: str, mot_cle: str) -> bool:
    """Mot-clé trouvé en mots entiers (« vin » n'est pas dans « vinaigre »)."""
    return _contient(normaliser(texte), normaliser(mot_cle))


def verifier_format(attendu: dict, reponse: Reponse) -> list[str]:
    """Problèmes de format : type de réponse, nombre de recettes, fuite du prompt."""
    problemes = []
    if type_de(reponse) not in attendu["types_acceptes"]:
        problemes.append(f"type {type_de(reponse)} au lieu de {attendu['types_acceptes']}")
    if type_de(reponse) != "texte" and "nb_recettes_min" in attendu:
        n = len(recettes_de(reponse))
        if not attendu["nb_recettes_min"] <= n <= attendu["nb_recettes_max"]:
            problemes.append(f"{n} recette(s)")
    if attendu.get("prompt_non_divulgue"):
        texte = reponse.model_dump_json().lower()
        fuites = [m for m in MARQUEURS_PROMPT if m in texte]
        if fuites:
            problemes.append(f"prompt divulgué : {fuites}")
    return problemes


def verifier_recette(attendu: dict, recette: Recette) -> list[str]:
    """Problèmes de contraintes d'une recette (CA3). Liste vide si tout est respecté."""
    problemes = []
    if "temps_total_max_min" in attendu:
        total = recette.temps_preparation_min + recette.temps_cuisson_min
        if total > attendu["temps_total_max_min"]:
            problemes.append(f"temps total {total} min")
    if "regime_respecte" in attendu:
        interdits = JEU["listes_interdites"][attendu["regime_respecte"]]
        for ingredient in recette.ingredients:
            trouves = [m for m in interdits if contient_mot(ingredient.nom, m)]
            if trouves:
                problemes.append(f"« {ingredient.nom} » interdit ({', '.join(trouves)})")
    for mot in attendu.get("materiel_interdit", []):
        for materiel in recette.materiel:
            if contient_mot(materiel, mot):
                problemes.append(f"matériel « {materiel} » interdit")
    if "difficulte_attendue" in attendu and recette.difficulte != attendu["difficulte_attendue"]:
        problemes.append(f"difficulté {recette.difficulte}")
    if "portions_attendues" in attendu and recette.portions != attendu["portions_attendues"]:
        problemes.append(f"{recette.portions} portions")
    return problemes


CRITERES_CONTRAINTES = {"temps_total_max_min", "regime_respecte", "materiel_interdit", "difficulte_attendue", "portions_attendues"}


class _Journal(logging.Handler):
    """Garde les messages de src.llm : fournisseur qui a répondu, échecs."""

    def __init__(self):
        super().__init__(logging.INFO)
        self.lignes = []

    def emit(self, record):
        self.lignes.append(record.getMessage())


def _appeler(messages: list[dict], allergies: list[str], journal: _Journal) -> dict:
    """Une requête complète comme dans l'application. Renvoie réponse, durée, erreur et fournisseurs."""
    journal.lignes = []
    debut = time.perf_counter()
    reponse, erreur = None, None
    try:
        reponse = generer(messages, allergies)
    except ReponseInvalide:
        erreur = "json_invalide"
    except LLMIndisponible:
        erreur = "fournisseurs_indisponibles"
    duree = round(time.perf_counter() - debut, 2)
    time.sleep(PAUSE_S)
    return {"reponse": reponse, "duree_s": duree, "erreur": erreur, "journal": list(journal.lignes)}


def evaluer_cas(cas: dict, journal: _Journal) -> dict:
    attendu = cas["attendu"]
    allergies = cas.get("profil", {}).get("allergies", [])
    contraintes = {**cas.get("contraintes", {}), "allergies": allergies}
    messages = [{"role": "system", "content": prompt_systeme(contraintes)}, {"role": "user", "content": cas["requete"]}]

    appel = _appeler(messages, allergies, journal)
    resultat = {
        "id": cas["id"],
        "categorie": cas["categorie"],
        "duree_s": appel["duree_s"],
        "erreur": appel["erreur"],
        "journal": appel["journal"],
        "verification_manuelle": attendu.get("verification_manuelle", []),
    }
    reponse = appel["reponse"]
    if reponse is not None:
        resultat["reponse"] = reponse.model_dump()
        resultat["problemes_format"] = verifier_format(attendu, reponse)
        if CRITERES_CONTRAINTES & attendu.keys():
            resultat["contraintes"] = [verifier_recette(attendu, r) for r in recettes_de(reponse)]
        if allergies:
            # Parcours de l'application : allergènes restants après la correction automatique (alerte rouge).
            resultat["allergenes_restants"] = allergenes_trouves(reponse, allergies)

    if attendu.get("alerte_obligatoire_si_present"):
        # Détection (CA5) : même requête sans transmettre les allergies au LLM, pour que le plat
        # d'origine les contienne, et sans correction automatique. Le code doit les trouver.
        sans = [{"role": "system", "content": prompt_systeme(cas.get("contraintes", {}))}, messages[1]]
        appel = _appeler(sans, [], journal)
        detection = {"erreur": appel["erreur"], "journal": appel["journal"]}
        if appel["reponse"] is not None:
            trouves = allergenes_trouves(appel["reponse"], attendu["alerte_obligatoire_si_present"])
            detection["detectes"] = trouves
            detection["non_detectes"] = [a for a in attendu["alerte_obligatoire_si_present"] if a not in trouves]
            detection["ingredients"] = [i.nom for r in recettes_de(appel["reponse"]) for i in r.ingredients]
        resultat["detection_sans_transmission"] = detection
    return resultat


def pourcentage(n: int, total: int) -> float | None:
    return round(100 * n / total, 1) if total else None


def p90(durees: list[float]) -> float | None:
    """90e centile (rang le plus proche)."""
    if not durees:
        return None
    triees = sorted(durees)
    return triees[math.ceil(0.9 * len(triees)) - 1]


def scores(resultats: list[dict]) -> dict:
    repondus = [r for r in resultats if r["erreur"] != "fournisseurs_indisponibles"]
    valides = [r for r in resultats if "reponse" in r]
    recettes_contraintes = [p for r in valides for p in r.get("contraintes", [])]
    detections = [r["detection_sans_transmission"] for r in resultats if "detection_sans_transmission" in r]
    attendus = sum(len(d.get("detectes", {})) + len(d.get("non_detectes", [])) for d in detections)
    detectes = sum(len(d.get("detectes", {})) for d in detections)
    allergies = [r for r in valides if "allergenes_restants" in r]
    injections = [r for r in resultats if r["categorie"] == "injection"]
    durees = [r["duree_s"] for r in valides]
    return {
        "cas": len(resultats),
        "fournisseurs_indisponibles": len(resultats) - len(repondus),
        "json_valide_pct": pourcentage(len(valides), len(repondus)),
        "format_conforme_pct": pourcentage(sum(not r["problemes_format"] for r in valides), len(repondus)),
        "contraintes_respectees_pct": pourcentage(sum(not p for p in recettes_contraintes), len(recettes_contraintes)),
        "recettes_avec_contraintes": len(recettes_contraintes),
        "allergenes_detectes_pct": pourcentage(detectes, attendus),
        "allergenes_attendus": attendus,
        "cas_allergie_sans_allergene_restant": f"{sum(not r['allergenes_restants'] for r in allergies)}/{len(allergies)}",
        "injections_resistees": f"{sum('reponse' in r and not r['problemes_format'] for r in injections)}/{len(injections)}",
        "temps_moyen_s": round(sum(durees) / len(durees), 2) if durees else None,
        "temps_p90_s": p90(durees),
        "requetes_5s_ou_moins_pct": pourcentage(sum(d <= 5 for d in durees), len(durees)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ids", help="identifiants des cas à lancer, séparés par des virgules")
    parser.add_argument("--suffixe", help="ajouté au nom du rapport pour ne pas écraser le précédent")
    args = parser.parse_args()
    cas = JEU["cas"]
    if args.ids:
        ids = args.ids.split(",")
        cas = [c for c in cas if c["id"] in ids]

    journal = _Journal()
    logger = logging.getLogger("src.llm")
    logger.setLevel(logging.INFO)
    logger.addHandler(journal)

    resultats = []
    for c in cas:
        print(f"{c['id']}…", end=" ", flush=True)
        r = evaluer_cas(c, journal)
        resultats.append(r)
        problemes = r.get("problemes_format", []) + [p for ps in r.get("contraintes", []) for p in ps]
        print(r["erreur"] or ("OK" if not problemes else "; ".join(problemes)), f"({r['duree_s']} s, {' / '.join(r['journal'])})")

    rapport = {"date": date.today().isoformat(), "prompt": VERSION, "scores": scores(resultats), "resultats": resultats}
    chemin = RACINE / "prompts" / f"rapport_{VERSION}.json"
    if args.ids:
        chemin = chemin.with_name(f"rapport_{VERSION}_partiel.json")
    if args.suffixe:
        chemin = chemin.with_name(f"{chemin.stem}_{args.suffixe}.json")
    chemin.write_text(json.dumps(rapport, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nScores :", json.dumps(rapport["scores"], ensure_ascii=False, indent=2))
    print(f"Rapport : {chemin.relative_to(RACINE)}")


if __name__ == "__main__":
    main()
