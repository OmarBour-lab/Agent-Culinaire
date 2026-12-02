"""Stockage SQLite local du profil (allergies), seulement après consentement explicite."""

import json
import sqlite3
from pathlib import Path

CHEMIN = Path(__file__).parent.parent / "agent_culinaire.db"


def _executer(requete: str, parametres: tuple = ()) -> tuple | None:
    """Exécute une requête, valide la transaction, ferme la connexion et renvoie la première ligne."""
    connexion = sqlite3.connect(CHEMIN)
    try:
        # Un seul profil local : la ligne d'identifiant 1.
        connexion.execute(
            "CREATE TABLE IF NOT EXISTS profil (id INTEGER PRIMARY KEY CHECK (id = 1), allergies TEXT NOT NULL)"
        )
        ligne = connexion.execute(requete, parametres).fetchone()
        connexion.commit()
        return ligne
    finally:
        connexion.close()


def charger_allergies() -> list[str] | None:
    """Allergies enregistrées, ou None si aucun profil n'est enregistré."""
    ligne = _executer("SELECT allergies FROM profil WHERE id = 1")
    return json.loads(ligne[0]) if ligne else None


def enregistrer_allergies(allergies: list[str]) -> None:
    _executer("INSERT OR REPLACE INTO profil (id, allergies) VALUES (1, ?)", (json.dumps(allergies),))


def supprimer_profil() -> None:
    _executer("DELETE FROM profil")
