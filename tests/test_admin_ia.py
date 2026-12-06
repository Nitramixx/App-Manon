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
