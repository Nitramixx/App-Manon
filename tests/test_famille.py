"""Ma famille : la page s'ouvre, liste les proches et se trouve dans Regarder."""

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
    assert liste[0]["photo"] == "/static/photos/a.jpg"
    assert liste[2]["photo"] == ""          # chemin refusé : initiale à la place
    assert all(p["coucou"] == "" for p in liste)


def test_page_famille(base):
    from app import app

    page = app.test_client().get("/famille").data.decode("utf-8")
    assert 'id="famille-canvas"' in page
    assert "js/famille.js" in page
    assert '"nom": "Mamie"' in page or '"nom":"Mamie"' in page


def test_tuile_dans_regarder():
    from app import app

    regarder = app.test_client().get("/regarder").data.decode("utf-8")
    assert 'href="/famille"' in regarder
