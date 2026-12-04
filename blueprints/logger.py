"""Réception du journal de clics. Aucune réponse n'est montrée à Manon."""

import json
import os
import threading
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify, request

from config_ia import (
    LOG_MAX_BYTES,
    LOG_MAX_EVENTS,
    LOG_RETENTION_DAYS,
    LOG_TARGET_MAX_LEN,
    logs_clicks_dir,
)

logger_bp = Blueprint("manon_logger", __name__)

_write_lock = threading.Lock()
_purged = False


def _clip(value, limit):
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    return text[:limit]


def _number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _clip_data(raw):
    if not isinstance(raw, dict):
        return None
    cleaned = {}
    for key, value in list(raw.items())[:20]:
        name = _clip(key, 40)
        if not name:
            continue
        if isinstance(value, bool):
            cleaned[name] = value
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            cleaned[name] = value
        elif isinstance(value, str):
            cleaned[name] = value[:200]
    return cleaned


def sanitize_event(raw):
    """Retourne un événement stockable, ou None s'il est inutilisable."""
    if not isinstance(raw, dict):
        return None
    kind = raw.get("type")
    if not isinstance(kind, str):
        return None
    kind = kind.strip()
    if not kind or len(kind) > 40:
        return None

    event = {
        "type": kind,
        "ts": _clip(raw.get("ts"), 40),
        "server_ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "session_id": _clip(raw.get("session_id"), 80),
        "page": _clip(raw.get("page"), 200),
        "game": _clip(raw.get("game"), 40),
        "target": _clip(raw.get("target"), LOG_TARGET_MAX_LEN),
    }
    if isinstance(raw.get("interactive"), bool):
        event["interactive"] = raw["interactive"]
    for coord in ("x", "y"):
        number = _number(raw.get(coord))
        if number is not None:
            event[coord] = max(0.0, min(1.0, number))
    viewport = raw.get("viewport")
    if isinstance(viewport, dict):
        width = _number(viewport.get("w"))
        height = _number(viewport.get("h"))
        if width is not None and height is not None:
            event["viewport"] = {
                "w": max(0, min(10000, int(width))),
                "h": max(0, min(10000, int(height))),
            }
    extra = _clip_data(raw.get("data"))
    if extra:
        event["data"] = extra
    return event


def purge_old_logs(today=None):
    folder = logs_clicks_dir()
    if not os.path.isdir(folder):
        return
    current = today or date.today()
    cutoff = current - timedelta(days=LOG_RETENTION_DAYS)
    for name in os.listdir(folder):
        if not name.endswith(".jsonl"):
            continue
        try:
            day = datetime.strptime(name[:-6], "%Y-%m-%d").date()
        except ValueError:
            continue
        if day < cutoff:
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass


def append_events(events, today=None):
    folder = logs_clicks_dir()
    os.makedirs(folder, exist_ok=True)
    day = (today or date.today()).strftime("%Y-%m-%d")
    path = os.path.join(folder, day + ".jsonl")
    payload = "".join(json.dumps(event, ensure_ascii=False) + "\n" for event in events)
    with _write_lock:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
    return path


def _extract_events(payload):
    if isinstance(payload, list):
        return payload
    if isinstance(payload, dict) and isinstance(payload.get("events"), list):
        return payload["events"]
    return None


@logger_bp.before_app_request
def _purge_once():
    global _purged
    if _purged:
        return
    _purged = True
    purge_old_logs()


@logger_bp.route("/api/log", methods=["POST"])
def api_log():
    if request.content_length is not None and request.content_length > LOG_MAX_BYTES:
        return jsonify({"ok": False, "error": "payload_too_large"}), 413
    raw = request.get_data(cache=True) or b""
    if len(raw) > LOG_MAX_BYTES:
        return jsonify({"ok": False, "error": "payload_too_large"}), 413
    if not raw:
        return jsonify({"ok": False, "error": "empty"}), 400
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return jsonify({"ok": False, "error": "invalid_json"}), 400

    incoming = _extract_events(payload)
    if incoming is None:
        return jsonify({"ok": False, "error": "invalid_payload"}), 400
    if len(incoming) > LOG_MAX_EVENTS:
        return jsonify({"ok": False, "error": "too_many_events"}), 413

    stored = []
    skipped = 0
    for item in incoming:
        event = sanitize_event(item)
        if event is None:
            skipped += 1
            continue
        stored.append(event)
    if stored:
        append_events(stored)
    return jsonify({"ok": True, "stored": len(stored), "skipped": skipped})
