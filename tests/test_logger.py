import json
from datetime import date, timedelta

import pytest
from flask import Flask

from blueprints.logger import logger_bp, purge_old_logs, sanitize_event
from config_ia import LOG_TARGET_MAX_LEN


@pytest.fixture
def logs_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_LOGS_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def client(logs_dir):
    app = Flask(__name__)
    app.config["TESTING"] = True
    app.register_blueprint(logger_bp)
    return app.test_client()


def _read_lines(logs_dir):
    path = logs_dir / f"{date.today().strftime('%Y-%m-%d')}.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def test_valid_batch_is_stored(client, logs_dir):
    response = client.post("/api/log", json={"events": [{
        "type": "click",
        "ts": "2026-12-04T12:00:00Z",
        "session_id": "abc",
        "page": "/jeux",
        "game": "voiture",
        "target": "jeu-voiture-gauche",
        "x": 0.25,
        "y": 1.4,
        "viewport": {"w": 1280, "h": 800},
        "interactive": True,
    }]})
    assert response.status_code == 200
    body = response.get_json()
    assert body["stored"] == 1
    assert body["skipped"] == 0
    stored = _read_lines(logs_dir)
    assert stored[0]["target"] == "jeu-voiture-gauche"
    assert stored[0]["page"] == "/jeux"
    assert stored[0]["game"] == "voiture"
    assert stored[0]["x"] == 0.25
    assert stored[0]["y"] == 1.0
    assert stored[0]["interactive"] is True
    assert stored[0]["viewport"] == {"w": 1280, "h": 800}
    assert "server_ts" in stored[0]


def test_empty_click_keeps_interactive_false(client, logs_dir):
    response = client.post("/api/log", json={"events": [{
        "type": "click",
        "page": "/",
        "target": "body",
        "interactive": False,
    }]})
    assert response.status_code == 200
    assert _read_lines(logs_dir)[0]["interactive"] is False


def test_invalid_event_is_skipped(client, logs_dir):
    response = client.post("/api/log", json={"events": [
        {"type": "page_view", "page": "/"},
        "ceci-n-est-pas-un-objet",
        {"type": ""},
        {"page": "/sans-type"},
        None,
    ]})
    assert response.status_code == 200
    body = response.get_json()
    assert body["stored"] == 1
    assert body["skipped"] == 4
    assert len(_read_lines(logs_dir)) == 1


def test_too_many_events_is_rejected(client, logs_dir):
    events = [{"type": "click", "target": "a"} for _ in range(201)]
    response = client.post("/api/log", json={"events": events})
    assert response.status_code == 413
    assert response.get_json()["error"] == "too_many_events"
    assert _read_lines(logs_dir) == []


def test_payload_over_64kb_is_rejected(client, logs_dir):
    raw = json.dumps({"events": [{"type": "click", "target": "x" * 70000}]}).encode("utf-8")
    assert len(raw) > 64 * 1024
    response = client.post("/api/log", data=raw, content_type="application/json")
    assert response.status_code == 413
    assert response.get_json()["error"] == "payload_too_large"
    assert _read_lines(logs_dir) == []


def test_target_is_truncated():
    event = sanitize_event({"type": "click", "target": "a" * 500})
    assert len(event["target"]) == LOG_TARGET_MAX_LEN


def test_old_log_files_are_deleted(logs_dir):
    old = logs_dir / f"{(date.today() - timedelta(days=LOG_DAYS_PLUS)).strftime('%Y-%m-%d')}.jsonl"
    fresh = logs_dir / f"{date.today().strftime('%Y-%m-%d')}.jsonl"
    old.write_text("{}\n", encoding="utf-8")
    fresh.write_text("{}\n", encoding="utf-8")
    purge_old_logs()
    assert not old.exists()
    assert fresh.exists()


LOG_DAYS_PLUS = 181


def test_app_exposes_log_route():
    import app as manon_app
    rules = {rule.rule for rule in manon_app.app.url_map.iter_rules()}
    assert "/api/log" in rules
