"""Résout les fichiers audio déjà générés. Aucun appel réseau."""

import json
import os

from config_ia import BASE_DIR, DEFAULT_VOICE_SLUG


def voices_root():
    return os.path.join(BASE_DIR, "static", "audio", "voices")


def read_manifest(slug):
    if not slug:
        return None
    path = os.path.join(voices_root(), slug, "manifest.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _file_url(slug, relative):
    if not relative or ".." in relative.replace("\\", "/"):
        return None
    relative = relative.replace("\\", "/").lstrip("/")
    full = os.path.join(voices_root(), slug, *relative.split("/"))
    if not os.path.isfile(full):
        return None
    return "/static/audio/voices/" + slug + "/" + relative


def resolve_audio(item_id, active_slug):
    """Voix active, puis voix par défaut, sinon None (le navigateur parlera)."""
    slugs = []
    if active_slug and active_slug not in slugs:
        slugs.append(active_slug)
    if DEFAULT_VOICE_SLUG not in slugs:
        slugs.append(DEFAULT_VOICE_SLUG)
    for slug in slugs:
        manifest = read_manifest(slug)
        if not manifest:
            continue
        item = (manifest.get("items") or {}).get(item_id)
        if not isinstance(item, dict) or item.get("status") != "ok":
            continue
        url = _file_url(slug, item.get("file"))
        if url:
            return url
    return None


def active_slug(db):
    settings = db.get("voice_settings") if isinstance(db, dict) else None
    if isinstance(settings, dict) and settings.get("active"):
        return str(settings["active"])
    return ""
