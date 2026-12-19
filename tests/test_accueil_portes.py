"""Accueil à trois portes : dernier jeu, bandeau du calendrier, pages École et Regarder."""

import json
from datetime import datetime

import pytest

from services import parcours


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Une database.json jetable : jamais celle de Manon."""
    chemin = tmp_path / "database.json"
    chemin.write_text(json.dumps({"photo": [
        {"id": 1, "path": "static/photos/a.jpg", "tags": ["Puzzle", "Famille"]},
        {"id": 2, "path": "static/photos/b.jpg", "tags": ["puzzle"]},
        {"id": 3, "path": "static/photos/c.jpg", "tags": ["Famille"]},
    ]}), encoding="utf-8")
    monkeypatch.setattr("services.storage.database_path", lambda: str(chemin))
    return lambda: json.loads(chemin.read_text(encoding="utf-8"))


def test_sans_historique_on_lance_les_ballons():
    jeu, detail = parcours.dernier_jeu({})
    assert (jeu["cle"], detail) == ("ballons", None)
    assert parcours.dernier_jeu({"dernier_jeu": {"cle": "inconnu"}})[0]["cle"] == "ballons"


def test_ouvrir_un_jeu_le_retient(base):
    parcours.noter_fichier("solitaire/index.html")
    assert base()["dernier_jeu"] == {"cle": "cartes", "detail": None}
    parcours.noter_fichier("voiture/images/sprites.png")  # une image n'est pas une partie
    parcours.noter_fichier("bubble/bubble-shooter.html")
    assert base()["dernier_jeu"]["cle"] == "cartes"
    parcours.noter_jeu("puzzle", 2)
    jeu, detail = parcours.dernier_jeu(base())
    assert (jeu["cle"], detail) == ("puzzle", 2)
    assert len(base()["photo"]) == 3


def test_photo_ou_album_supprime_ouvre_le_menu():
    assert parcours.dernier_jeu({"dernier_jeu": {"cle": "puzzle", "detail": 9}, "photo": []})[1] is None
    assert parcours.dernier_jeu({"dernier_jeu": {"cle": "memory", "detail": "Mer"}, "photo": []})[1] is None


def test_encore_passe_au_puzzle_suivant_puis_reprend(base):
    db = base()
    assert parcours.puzzle_suivant(db, 1) == 2
    assert parcours.puzzle_suivant(db, 2) == 1
    assert parcours.puzzle_suivant(db, 3) == 1
    assert parcours.puzzle_suivant({}, 7) == 7


def test_bandeau_maintenant_ensuite():
    taches = [
        {"unique_id": "a", "time": "07:00", "title": "Petit déjeuner"},
        {"unique_id": "b", "time": "12:00", "title": "Déjeuner"},
        {"unique_id": "c", "time": "17:00", "title": "Goûter"},
        {"unique_id": "d", "time": "", "title": "Sans heure"},
    ]

    def titres(heure, minute, faites=()):
        paire = parcours.maintenant_ensuite(taches, set(faites), datetime(2026, 12, 19, heure, minute))
        return tuple(t["title"] if t else None for t in paire)

    assert titres(6, 0) == (None, "Petit déjeuner")
    assert titres(12, 30) == ("Déjeuner", "Goûter")
    assert titres(12, 30, ["b"]) == (None, "Goûter")   # validé : temps libre
    assert titres(15, 30) == (None, "Goûter")          # plus de 3 h : temps libre
    assert titres(17, 5) == ("Goûter", None)
    assert titres(23, 0) == (None, None)


def test_pages_et_liens():
    from app import app

    client = app.test_client()
    accueil = client.get("/").data.decode("utf-8")
    for lien in ('href="/jeux/jouer"', 'href="/ecole"', 'href="/regarder"', 'href="/planning#media-focus"'):
        assert lien in accueil
    assert accueil.count("card-link porte") == 3
    ecole = client.get("/ecole").data.decode("utf-8")
    assert 'href="/writing"' in ecole and 'href="/compter"' in ecole
    regarder = client.get("/regarder").data.decode("utf-8")
    for lien in ('href="/music"', 'href="/photos"', 'href="/videos"', 'href="/story_menu"'):
        assert lien in regarder
    jeux = client.get("/jeux").data.decode("utf-8")
    assert jeux.count("card-link") == len(parcours.JEUX) == 8
    assert 'href="/memory"' in jeux


def test_tous_les_jeux_ont_la_maison_et_autre_jeu():
    import os

    racine = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "games")
    for dossier in parcours.DOSSIERS:
        with open(os.path.join(racine, dossier, "index.html"), encoding="utf-8") as handle:
            page = handle.read()
        assert 'class="maison-btn" href="/"' in page, dossier
        assert 'class="autre-jeu-btn" href="/jeux"' in page, dossier
