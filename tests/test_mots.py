import json
from pathlib import Path

from flask import Flask

from blueprints.mots import mots_bp


def test_results_adapt_without_touching_the_real_database(tmp_path, monkeypatch):
    real = Path("database.json")
    before = real.stat().st_mtime_ns
    target = tmp_path / "database.json"
    target.write_text('{"music": [{"id": 1}]}', encoding="utf-8")
    monkeypatch.setenv("MANON_DATABASE", str(target))

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(mots_bp)
    client = app.test_client()

    response = None
    for _ in range(10):
        response = client.post("/writing/api/resultat/Tout", json={
            "mot": "CHAT",
            "erreurs": 0,
            "aide": False,
            "duree": 3.5,
        })
        assert response.status_code == 200

    body = response.get_json()
    assert body["promoted"] is True
    assert body["tour"]["palier"] == "1b"
    assert body["tour"]["mot"] != ""
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["music"] == [{"id": 1}]
    assert saved["mots"]["palier"] == "1b"
    assert saved["mots"]["window"] == []
    assert saved["mots"]["recent"][0]["mot"] == "CHAT"
    assert saved["mots"]["recent"][0]["erreurs"] == 0
    assert real.stat().st_mtime_ns == before
    assert list(tmp_path.glob("*.tmp")) == []


def test_writing_theme_uses_only_its_words(tmp_path, monkeypatch):
    target = tmp_path / "database.json"
    target.write_text(json.dumps({"writing_words": [
        {"word": "DRAGON", "tags": ["Chateau"]},
        {"word": "CHAT", "tags": ["NATURE"]},
    ]}), encoding="utf-8")
    monkeypatch.setenv("MANON_DATABASE", str(target))
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(mots_bp)
    client = app.test_client()
    tour = client.get("/writing/api/tour/Chateau").get_json()
    assert tour["mot"] == "DRAGON"
    assert tour["image"].endswith("DRAGON.png")


def test_invalid_result_still_returns_a_playable_tour(tmp_path, monkeypatch):
    target = tmp_path / "database.json"
    target.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("MANON_DATABASE", str(target))
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(mots_bp)
    client = app.test_client()
    response = client.post("/writing/api/resultat/Tout", json={"mot": "", "erreurs": "non", "aide": "oui"})
    assert response.status_code == 200
    tour = response.get_json()["tour"]
    assert tour["letters"]
    assert tour["positions"]
