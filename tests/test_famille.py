"""Ma famille : la page s'ouvre, liste les proches et sert d'écran de veille à l'accueil."""

import json

import pytest


@pytest.fixture
def base(tmp_path, monkeypatch):
    """Une database.json jetable : jamais celle de Manon."""
    chemin = tmp_path / "database.json"
    chemin.write_text(json.dumps({"photo": [
        {"id": 1, "path": "static/photos/a.jpg", "personnes": ["Mamie", "Papa"]},
        {"id": 2, "path": "static/photos/b.jpg", "personnes": ["mamie"]},
        {"id": 3, "path": "../secret.jpg", "personnes": ["Tata"]},
    ]}), encoding="utf-8")
    monkeypatch.setattr("services.storage.database_path", lambda: str(chemin))
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path / "audio"))
    return chemin


def test_un_visage_par_personne(base):
    from blueprints.famille import proches
    from services.storage import load_db

    liste = proches(load_db())
    assert [p["nom"] for p in liste] == ["Mamie", "Papa", "Tata"]
    assert liste[0]["photo"] == "/static/photos/b.jpg"   # seule sur la photo, plutôt qu'avec Papa
    assert liste[1]["photo"] == "/static/photos/a.jpg"
    assert liste[2]["photo"] == ""          # chemin refusé : initiale à la place
    assert all(p["coucou"] == "" for p in liste)


def test_page_famille(base):
    from app import app

    page = app.test_client().get("/famille").data.decode("utf-8")
    assert 'id="famille-canvas"' in page
    assert "js/famille.js" in page
    assert '"nom": "Mamie"' in page or '"nom":"Mamie"' in page


def test_veille_depuis_l_accueil():
    from app import app

    client = app.test_client()
    accueil = client.get("/").data.decode("utf-8")
    assert 'window.location.href = "/famille"' in accueil
    assert accueil.count("card-link porte") == 3     # pas de quatrième porte
    assert 'href="/famille"' not in client.get("/regarder").data.decode("utf-8")


def test_bulles_de_l_accueil(base):
    from app import app

    client = app.test_client()
    data = client.get("/api/famille").get_json()
    assert [p["nom"] for p in data] == ["Mamie", "Papa", "Tata"]
    assert "js/famille_bulles.js" in client.get("/").data.decode("utf-8")
