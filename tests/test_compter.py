import json
from pathlib import Path

from flask import Flask

from blueprints.compter import compter_bp
from services.compter import apply_result, normalize, photo_choices, plan_session
from services.tts_mistral import list_generation_items


def _state(**kwargs):
    base = {"knower": 0, "phase": "voir", "window": [], "locked": False, "recent": []}
    base.update(kwargs)
    return base


def test_first_session_teaches_one_and_ends_on_a_look():
    session = plan_session(_state(), "ballons", [], "", __import__("random").Random(0))
    assert session["target"] == 1
    assert session["phase"] == "voir"
    assert len(session["trials"]) == 4
    assert session["trials"][0]["review"] is False
    assert session["trials"][0]["kind"] == "voir"
    assert session["trials"][0]["n"] == 1
    assert session["trials"][0]["lines"]["intro"]["text"] == "Il y en a un !"
    assert session["trials"][-1]["review"] is True
    assert session["trials"][-1]["kind"] == "voir"
    assert session["trials"][0]["face"]["emoji"] == "🎈"
    assert session["trials"][0]["face"] is session["trials"][-1]["face"]


def test_known_numbers_are_reviewed_around_the_new_one():
    import random
    session = plan_session(_state(knower=2, phase="voir"), "chats", [], "", random.Random(1))
    assert session["target"] == 3
    assert session["trials"][0]["review"] is True
    assert session["trials"][0]["kind"] == "compter"
    assert session["trials"][0]["n"] <= 2
    assert session["trials"][1]["review"] is False
    assert session["trials"][1]["n"] == 3
    assert session["trials"][1]["kind"] == "voir"
    assert session["trials"][-1]["review"] is True
    assert session["trials"][-1]["kind"] == "voir"
    assert session["trials"][-1]["n"] <= 2


def test_give_n_offers_more_objects_than_the_answer():
    session = plan_session(_state(knower=2, phase="donne"), "etoiles", [], "", __import__("random").Random(0))
    teaching = [item for item in session["trials"] if not item["review"]]
    assert teaching[0]["kind"] == "donne"
    assert teaching[0]["n"] == 3
    assert teaching[0]["pool"] > teaching[0]["n"]
    assert teaching[0]["prompt"] is True
    assert teaching[0]["lines"]["intro"]["text"] == "Donne-moi trois !"


def test_probe_hides_the_ghost_slots():
    session = plan_session(_state(knower=0, phase="sonde"), "ballons", [], "", __import__("random").Random(0))
    probe = session["trials"][0]
    assert probe["kind"] == "donne"
    assert probe["prompt"] is False
    assert probe["pool"] > probe["n"]


def test_two_looks_open_the_counting_phase():
    state, info = apply_result(_state(), 1, "voir", True, False, False)
    assert info["changed"] is False
    assert state["phase"] == "voir"
    state, info = apply_result(state, 1, "voir", True, False, False)
    assert info["changed"] is True
    assert state["phase"] == "compter"
    assert state["window"] == []


def test_two_clean_probes_master_the_number():
    state = _state(phase="sonde")
    state, info = apply_result(state, 1, "donne", True, False, False)
    assert info["mastered"] is False
    assert state["knower"] == 0
    state, info = apply_result(state, 1, "donne", True, False, False)
    assert info["mastered"] is True
    assert state["knower"] == 1
    assert state["phase"] == "voir"


def test_two_helped_probes_return_to_the_ghosts():
    state = _state(knower=1, phase="sonde")
    state, _ = apply_result(state, 2, "donne", True, True, False)
    state, info = apply_result(state, 2, "donne", True, True, False)
    assert info["mastered"] is False
    assert info["changed"] is True
    assert state["phase"] == "donne"
    assert state["knower"] == 1


def test_review_and_lock_do_not_move_the_phase():
    state, info = apply_result(_state(phase="voir"), 1, "voir", True, False, True)
    assert state["phase"] == "voir"
    assert state["window"] == []
    assert info["changed"] is False
    locked, info = apply_result(_state(locked=True), 1, "voir", True, False, False)
    assert locked["phase"] == "voir"
    assert locked["window"] == []
    locked, info = apply_result(locked, 1, "voir", True, False, False)
    assert locked["phase"] == "voir"


def test_a_wrong_kind_does_not_change_phase():
    state, info = apply_result(_state(phase="compter"), 1, "voir", True, False, False)
    assert info["changed"] is False
    assert state["phase"] == "compter"
    assert state["window"] == []


def test_ceiling_sessions_only_review():
    session = plan_session(_state(knower=5, phase="sonde"), "ballons", [], "", __import__("random").Random(2))
    assert session["ceiling"] is True
    assert all(item["review"] for item in session["trials"])
    assert session["trials"][-1]["kind"] == "voir"
    state, info = apply_result(normalize({"knower": 5, "phase": "sonde"}), 5, "donne", True, False, False)
    assert state["knower"] == 5
    assert info["mastered"] is False


def test_one_family_photo_is_repeated_for_the_whole_session():
    import random
    photos = ["/static/photos/a.jpg", "/static/photos/b.jpg"]
    session = plan_session(_state(), "photos", photos, "", random.Random(1))
    srcs = {item["face"]["src"] for item in session["trials"]}
    assert srcs == {session["trials"][0]["face"]["src"]}
    assert session["trials"][0]["face"]["kind"] == "photo"
    assert session["theme"] == "photos"


def test_photo_paths_stay_inside_the_photo_folder(tmp_path, monkeypatch):
    monkeypatch.setattr("services.compter.BASE_DIR", str(tmp_path))
    folder = tmp_path / "static" / "photos"
    folder.mkdir(parents=True)
    (folder / "maman.jpg").write_bytes(b"x")
    urls = photo_choices({
        "photo": [
            {"path": "static/photos/maman.jpg", "tags": ["Famille"]},
            {"path": "../secrets/maman.jpg", "tags": ["Famille"]},
            {"path": "static/music/x.mp3", "tags": ["Famille"]},
        ]
    })
    assert urls == ["/static/photos/maman.jpg"]


def test_count_phrases_join_the_voice_catalog():
    items = {item["id"]: item for item in list_generation_items({"writing_words": []})}
    assert items["compter/ya-3"]["text"] == "Il y en a trois !"
    assert items["compter/donne-1"]["text"] == "Donne-moi un !"
    assert items["compter/on-compte"]["text"] == "On compte !"
    assert items["compter/repete"]["text"] == "Répète après moi."
    assert items["compter/bien-2"]["text"] == "C'est bien, il y en a deux !"
    assert items["compter/bravo"]["text"] == "Bravo Manon !"


def test_results_adapt_without_touching_the_real_database(tmp_path, monkeypatch):
    real = Path("database.json")
    before = real.stat().st_mtime_ns
    target = tmp_path / "database.json"
    target.write_text('{"music": [{"id": 1}]}', encoding="utf-8")
    monkeypatch.setenv("MANON_DATABASE", str(target))

    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(compter_bp)
    client = app.test_client()

    session = client.get("/compter/api/seance?theme=chats").get_json()
    assert session["trials"][0]["face"]["emoji"] == "🐱"
    response = None
    for _ in range(2):
        response = client.post("/compter/api/resultat", json={
            "n": 1, "kind": "voir", "success": True, "aide": False, "review": False,
        })
        assert response.status_code == 200
    body = response.get_json()
    assert body["phase"] == "compter"
    saved = json.loads(target.read_text(encoding="utf-8"))
    assert saved["music"] == [{"id": 1}]
    assert saved["compter"]["phase"] == "compter"
    assert real.stat().st_mtime_ns == before
