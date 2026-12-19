import io
from pathlib import Path

import pytest
from flask import Flask

from blueprints.admin_voix import admin_bp

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def app():
    application = Flask(
        __name__,
        template_folder=str(ROOT / "templates"),
        static_folder=str(ROOT / "static"),
    )
    application.config["TESTING"] = True
    application.config["SECRET_KEY"] = "test"

    @application.route("/admin")
    def admin():
        return "hub"

    @application.route("/admin/process/<category>")
    def admin_process(category):
        return category

    application.register_blueprint(admin_bp)
    return application


def test_voices_live_under_main_admin(app, tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_DATABASE", str(tmp_path / "database.json"))
    (tmp_path / "database.json").write_text("{}", encoding="utf-8")
    client = app.test_client()
    response = client.get("/admin/voix")
    assert response.status_code == 200
    assert b"Ajouter une voix" in response.data


def test_voice_new_page_is_in_admin_hub_tree(app):
    client = app.test_client()
    response = client.get("/admin/voix/nouvelle")
    assert response.status_code == 200
    assert b"Panneau d'administration" in response.data or "administration".encode() in response.data.lower()
    assert b'name="sample_recorded"' in response.data


def _stub_voice_creation(monkeypatch):
    seen = {}

    def save_sample(slug, sample, filename="sample.wav"):
        seen["size"] = len(sample)
        seen["filename"] = filename
        return slug + ".wav"

    def create_cloned_voice(name, sample_bytes, sample_filename="sample.wav", client=None):
        seen["api_size"] = len(sample_bytes)
        return {"voice_id": "voice_test", "created_at": "2026-01-01T00:00:00", "expires_at": None}

    monkeypatch.setattr("blueprints.admin_voix.tts_mistral.mistral_configured", lambda: True)
    monkeypatch.setattr("blueprints.admin_voix.tts_mistral.save_sample", save_sample)
    monkeypatch.setattr("blueprints.admin_voix.tts_mistral.create_cloned_voice", create_cloned_voice)
    monkeypatch.setattr("blueprints.admin_voix.tts_mistral.register_voice_meta", lambda meta: None)
    monkeypatch.setattr("blueprints.admin_voix.tts_mistral.set_active_voice", lambda slug: None)
    monkeypatch.setattr("blueprints.admin_voix.tts_mistral.generate_all", lambda slug: None)
    return seen


def _use_empty_db(monkeypatch, tmp_path):
    monkeypatch.setenv("MANON_DATABASE", str(tmp_path / "database.json"))
    (tmp_path / "database.json").write_text("{}", encoding="utf-8")


def test_thirty_second_recording_file_is_accepted(app, tmp_path, monkeypatch):
    """30 s de WAV 48 kHz dépassent 500 Ko : le fichier multipart doit passer."""
    _use_empty_db(monkeypatch, tmp_path)
    seen = _stub_voice_creation(monkeypatch)
    app.config["MAX_FORM_MEMORY_SIZE"] = 500_000
    payload = b"\x00" * (48_000 * 2 * 30)
    client = app.test_client()
    response = client.post(
        "/admin/voix/nouvelle",
        data={
            "name": "Martin",
            "consent": "on",
            "sample_recorded": (io.BytesIO(payload), "record.wav"),
        },
    )
    assert response.status_code == 302
    assert seen["size"] == len(payload)
    assert seen["filename"] == "record.wav"


def test_base64_recording_over_default_limit_is_rejected(app, tmp_path, monkeypatch):
    _use_empty_db(monkeypatch, tmp_path)
    _stub_voice_creation(monkeypatch)
    app.config["MAX_FORM_MEMORY_SIZE"] = 500_000
    client = app.test_client()
    response = client.post(
        "/admin/voix/nouvelle",
        data={
            "name": "Martin",
            "consent": "on",
            "sample_recorded_b64": "A" * 600_000,
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 413


def test_base64_recording_fits_when_form_limit_is_raised(app, tmp_path, monkeypatch):
    _use_empty_db(monkeypatch, tmp_path)
    seen = _stub_voice_creation(monkeypatch)
    app.config["MAX_FORM_MEMORY_SIZE"] = 16 * 1024 * 1024
    encoded = "A" * (4 * 1024 * 1024)
    client = app.test_client()
    response = client.post(
        "/admin/voix/nouvelle",
        data={
            "name": "Martin",
            "consent": "on",
            "sample_recorded_b64": encoded,
        },
        content_type="multipart/form-data",
    )
    assert response.status_code == 302
    assert seen["api_size"] > 500_000


def test_main_app_raises_form_memory_for_voice_samples():
    from app import app as application

    assert application.config["MAX_FORM_MEMORY_SIZE"] >= 4 * 1024 * 1024


def test_old_admin_ia_urls_are_gone(app):
    client = app.test_client()
    assert client.get("/admin/ia/voix").status_code == 404
    assert client.get("/admin/ia/login").status_code == 404


def _take_wav(seconds=0.4, rate=8000):
    import io
    import wave
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x10" * int(rate * seconds))
    buffer.seek(0)
    return buffer


def test_record_page_lists_every_line_to_read(app, tmp_path, monkeypatch):
    from services import tts_mistral
    monkeypatch.setenv("MANON_DATABASE", str(tmp_path / "database.json"))
    (tmp_path / "database.json").write_text('{"writing_words": []}', encoding="utf-8")
    monkeypatch.setattr(tts_mistral, "voices_audio_dir", lambda: str(tmp_path / "voices"))
    client = app.test_client()
    response = client.get("/admin/voix/enregistrer")
    assert response.status_code == 200
    page = response.data.decode("utf-8")
    assert "Enregistrer la voix" in page
    assert "Donne-moi deux !" in page
    assert "Donne-moi un !" in page
    assert "Comptage" in page
    assert "voice_takes.js" in page


def test_manual_take_is_saved_and_not_regenerated(app, tmp_path, monkeypatch):
    import json
    from services import tts_mistral
    monkeypatch.setenv("MANON_DATABASE", str(tmp_path / "database.json"))
    (tmp_path / "database.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr(tts_mistral, "voices_audio_dir", lambda: str(tmp_path / "voices"))
    client = app.test_client()
    response = client.post("/admin/voix/enregistrer", data={
        "item_id": "compter/ya-1",
        "audio": (_take_wav(), "prise.wav"),
    })
    assert response.status_code == 200
    body = response.get_json()
    assert body["ok"] is True
    assert body["url"].startswith("/static/audio/voices/defaut/compter/ya-1.wav")
    saved = tmp_path / "voices" / "defaut" / "compter" / "ya-1.wav"
    assert saved.is_file()
    manifest = json.loads((tmp_path / "voices" / "defaut" / "manifest.json").read_text(encoding="utf-8"))
    item = manifest["items"]["compter/ya-1"]
    assert item["source"] == "manuel"
    assert item["status"] == "ok"
    assert item["carrier_custom"] is True
    catalog = {row["id"]: row for row in tts_mistral.list_generation_items({})}
    assert tts_mistral.should_generate(catalog["compter/ya-1"], item, False, "voice_592") is False
    missing = client.post("/admin/voix/enregistrer", data={
        "item_id": "inconnu/phrase",
        "audio": (_take_wav(), "prise.wav"),
    })
    assert missing.status_code == 400
    short = client.post("/admin/voix/enregistrer", data={
        "item_id": "compter/ya-1",
        "audio": (_take_wav(0.05), "prise.wav"),
    })
    assert short.status_code == 400
