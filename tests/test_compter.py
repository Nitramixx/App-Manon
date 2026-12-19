import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

from flask import Flask

from blueprints.compter import compter_bp
from services.compter import apply_result, compter_state, normalize, plan_session, proches
from services.tts_mistral import list_generation_items

JOUR = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)


def _plan(knower=0, seed=0, theme="princesse", **state):
    return plan_session(dict(state, knower=knower), theme, "", random.Random(seed))


def _donne(state, n, premier, jours=0):
    return apply_result(state, n, "donne", premier, now=JOUR + timedelta(days=jours))


def test_a_session_shows_then_repeats_then_lets_her_decide():
    session = _plan(knower=2)
    assert [t["kind"] for t in session["trials"]] == ["regarde", "repete", "donne", "montre", "donne"]
    assert session["target"] == 3
    assert [t["n"] for t in session["trials"][:2]] == [3, 3]
    assert session["trials"][0]["lines"]["intro"]["text"] == "Regarde !"
    assert session["trials"][1]["lines"]["intro"]["text"] == "Répète après moi."


def test_giving_everything_or_always_the_same_never_works():
    for seed in range(30):
        for knower in range(6):
            donnes = [t for t in _plan(knower, seed)["trials"] if t["kind"] == "donne"]
            assert all(t["pool"] > t["n"] for t in donnes)
            if knower >= 1:
                assert donnes[0]["n"] != donnes[1]["n"]
    premiers = {[t for t in _plan(2, seed)["trials"] if t["kind"] == "donne"][0]["n"] for seed in range(30)}
    assert premiers >= {1, 2, 3}  # le nouveau nombre n'est pas toujours au même rang


def test_show_me_offers_two_different_plates():
    for seed in range(30):
        for knower in range(6):
            trial = _plan(knower, seed)["trials"][3]
            assert len(trial["assiettes"]) == 2 == len(set(trial["assiettes"]))
            assert trial["n"] in trial["assiettes"]
            assert all(1 <= n <= 5 for n in trial["assiettes"])


def test_every_possible_recount_has_a_phrase():
    trial = [t for t in _plan(4)["trials"] if t["kind"] == "donne" and t["n"] == 5][0]
    assert trial["pool"] == 6
    assert trial["lines"]["counts"][5]["text"] == "Six !"
    assert trial["lines"]["ya"][5]["text"] == "Il y en a six !"
    assert trial["lines"]["veut"]["text"] == "Moi, j'en veux cinq !"


def test_a_missed_number_comes_back():
    state = normalize({"knower": 4})
    state, _ = _donne(state, 2, False)
    for seed in range(10):
        session = plan_session(state, "lapin", "", random.Random(seed))
        assert sorted(t["n"] for t in session["trials"] if t["kind"] == "donne") == [2, 5]


def test_three_right_on_two_days_master_the_number():
    state = {"knower": 1}
    for essai in range(4):
        state, info = _donne(state, 2, True)
        assert info["mastered"] is False  # un seul jour ne suffit pas
    state, info = _donne(state, 2, True, jours=1)
    assert info["mastered"] is True
    assert (state["knower"], state["window"]) == (2, [])


def test_mistakes_never_lower_the_level_but_do_not_count():
    state = {"knower": 1}
    for jour in range(6):
        state, info = _donne(state, 2, jour % 2 == 0, jours=jour)
    assert state["knower"] == 1
    assert len(state["window"]) == 4


def test_only_her_own_choice_counts():
    state = {"knower": 1}
    for kind in ("regarde", "repete", "montre"):
        for jour in range(4):
            state, _ = apply_result(state, 2, kind, True, now=JOUR + timedelta(days=jour))
    state, _ = _donne(state, 1, True)  # un nombre déjà su
    assert state["window"] == [] and state["knower"] == 1
    locked, _ = _donne({"knower": 1, "locked": True}, 2, True)
    assert locked["window"] == []


def test_the_voice_is_noted_never_judged():
    state, info = apply_result({"knower": 1}, 2, "repete", True, repetes=0, attendus=2, now=JOUR)
    assert (state["recent"][0]["repetes"], state["recent"][0]["attendus"]) == (0, 2)
    assert info == {"mastered": False, "knower": 1}
    sans_micro, _ = apply_result({}, 1, "repete", True, now=JOUR)
    assert "attendus" not in sans_micro["recent"][0]


def test_old_progress_is_kept_without_its_old_steps():
    state = normalize({"knower": 2, "phase": "sonde", "locked": True,
                       "window": [{"success": True, "help_used": False}]})
    assert (state["knower"], state["window"], state["locked"]) == (2, [], True)
    assert (state["micro"], state["sensibilite"]) == (True, "normale")
    assert normalize({"micro": False, "sensibilite": "??"})["micro"] is False


def test_unknown_theme_falls_back():
    assert _plan(theme="ballons")["theme"] == "princesse"


def test_only_photos_of_one_relative_are_offered(tmp_path, monkeypatch):
    monkeypatch.setattr("services.compter.BASE_DIR", str(tmp_path))
    folder = tmp_path / "static" / "photos"
    folder.mkdir(parents=True)
    (folder / "a b.jpg").write_bytes(b"x")
    photo = "static/photos/a b.jpg"
    found = proches({"photo": [
        {"id": 1, "path": photo, "personnes": ["Maman"]},
        {"id": 2, "path": photo, "personnes": ["Manon"]},
        {"id": 3, "path": photo, "personnes": ["Papa", "Maman"]},
        {"id": 4, "path": photo},
        {"id": 5, "path": "../secrets/a.jpg", "personnes": ["Papa"]},
        {"id": 6, "path": "static/photos/absente.jpg", "personnes": ["Papa"]},
    ]})
    assert found == [{"id": 1, "prenom": "Maman", "src": "/static/photos/a%20b.jpg"}]
    assert proches({}) == []


def test_a_missing_sound_borrows_the_same_voice(monkeypatch):
    monkeypatch.setattr("services.compter.resolve_audio",
                        lambda key, slug: key if key in ("phrases/bravo", "compter/ya-1") else None)
    lines = plan_session({}, "lapin", "", random.Random(0))["trials"][0]["lines"]
    assert lines["bravo"] == {"text": "Bravo Manon !", "url": "phrases/bravo"}
    assert lines["bien"] == {"text": "Il y en a un !", "url": "compter/ya-1"}


def test_count_phrases_join_the_voice_catalog():
    items = {item["id"]: item for item in list_generation_items({"writing_words": []})}
    assert items["compter/ya-3"]["text"] == "Il y en a trois !"
    assert items["compter/donne-1"]["text"] == "Donne-moi un !"
    assert items["compter/bien-2"]["text"] == "C'est bien, il y en a deux !"
    assert items["compter/bravo"]["text"] == "Bravo Manon !"
    assert items["compter/repete"]["text"] == "Répète après moi."
    assert items["compter/fini"]["text"] == "C'est fini ? Touche-moi !"
    assert items["compter/touche"]["text"] == "Touche une assiette !"


def test_results_are_saved_without_touching_the_rest(tmp_path, monkeypatch):
    target = tmp_path / "database.json"
    target.write_text('{"music": [{"id": 1}]}', encoding="utf-8")
    monkeypatch.setenv("MANON_DATABASE", str(target))
    real = Path("database.json")
    before = real.stat().st_mtime_ns if real.exists() else None

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(compter_bp)
    client = app.test_client()
    session = client.get("/compter/api/seance?theme=lapin").get_json()
    assert session["aliment"].endswith("pomme.svg")
    assert session["micro"] == {"actif": True, "sensibilite": "normale"}
    response = client.post("/compter/api/resultat", json={"n": 1, "kind": "donne", "premier": True})
    assert response.get_json() == {"ok": True, "mastered": False, "knower": 0}
    assert client.post("/compter/api/resultat", data="x").status_code == 200
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["music"] == [{"id": 1}]
    assert len(compter_state(saved)["window"]) == 1
    assert (real.stat().st_mtime_ns if real.exists() else None) == before


def test_the_admin_keeps_the_microphone_settings(tmp_path, monkeypatch):
    from app import app

    target = tmp_path / "database.json"
    target.write_text('{"compter": {"knower": 2, "window": [{"premier": true, "jour": "2026-12-19"}]}}',
                      encoding="utf-8")
    monkeypatch.setenv("MANON_DATABASE", str(target))
    client = app.test_client()
    client.post("/admin/compter/lock", data={"knower": "2", "sensibilite": "haute"})
    state = compter_state(json.loads(target.read_text(encoding="utf-8")))
    assert (state["micro"], state["sensibilite"], len(state["window"])) == (False, "haute", 1)
    client.post("/admin/compter/lock", data={"knower": "3", "micro": "on", "sensibilite": "basse"})
    state = compter_state(json.loads(target.read_text(encoding="utf-8")))
    assert (state["knower"], state["micro"], state["window"]) == (3, True, [])
    assert "Autoriser et tester le micro" in client.get("/admin/compter").data.decode("utf-8")
