"""Pages admin : voix, paliers Écriture, journal.

Tout passe par le panneau `/admin` existant (pas un second hub).
"""

from __future__ import annotations

import base64
import json
import os
from datetime import datetime

from flask import (
    Blueprint,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from werkzeug.utils import secure_filename

from config_ia import (
    COMPTER_FENETRE,
    COMPTER_MAX,
    COMPTER_REUSSITES,
    DEFAULT_VOICE_SLUG,
    PALIER_ORDER,
    PALIERS,
    VOICE_SAMPLE_SCRIPT,
    logs_clicks_dir,
)
from services import tts_mistral
from services.audio_catalog import active_slug
from services.catalog import words_for
from services.compter import SENSIBILITES, compter_state
from services.compter import normalize as normalize_compter
from services.mots_flow import mots_state
from services.storage import load_db, update_db

admin_bp = Blueprint("admin_extra", __name__)


@admin_bp.route("/admin/voix")
def voices():
    db = load_db()
    active = (db.get("voice_settings") or {}).get("active") or ""
    voices_meta = list(db.get("voices") or [])
    rows = []
    for meta in voices_meta:
        slug = meta.get("slug")
        progress = tts_mistral.progress_for(slug, db)
        rows.append({**meta, "progress": progress, "active": slug == active})
    if not any(row.get("slug") == DEFAULT_VOICE_SLUG for row in rows):
        rows.insert(0, {
            "slug": DEFAULT_VOICE_SLUG,
            "name": "Défaut (Marie)",
            "voice_id": "voice_592",
            "created_at": None,
            "expires_at": None,
            "kind": "preset",
            "progress": tts_mistral.progress_for(DEFAULT_VOICE_SLUG, db),
            "active": active == DEFAULT_VOICE_SLUG or not active,
        })
    return render_template(
        "admin_voices.html",
        voices=rows,
        mistral_ok=tts_mistral.mistral_configured(),
        active=active,
    )


@admin_bp.route("/admin/voix/nouvelle", methods=["GET", "POST"])
def voice_new():
    if request.method == "GET":
        return render_template(
            "admin_voice_new.html",
            sample_script=VOICE_SAMPLE_SCRIPT,
            mistral_ok=tts_mistral.mistral_configured(),
        )
    if not tts_mistral.mistral_configured():
        flash("Clé Mistral absente : impossible de cloner une voix hors ligne.", "error")
        return redirect(url_for("admin_extra.voice_new"))

    name = (request.form.get("name") or "").strip()
    consent = request.form.get("consent") == "on"
    if not name:
        flash("Donne un nom à la voix.", "error")
        return redirect(url_for("admin_extra.voice_new"))
    if not consent:
        flash("La case de consentement est obligatoire.", "error")
        return redirect(url_for("admin_extra.voice_new"))

    upload = request.files.get("sample_file")
    recorded = request.files.get("sample_recorded")
    recorded_b64 = (request.form.get("sample_recorded_b64") or "").strip()
    sample = None
    filename = "sample.wav"
    if recorded_b64:
        raw = recorded_b64
        if "," in raw and raw.lower().startswith("data:"):
            raw = raw.split(",", 1)[1]
        try:
            sample = base64.b64decode(raw)
        except Exception:
            sample = None
        filename = secure_filename(request.form.get("sample_recorded_name") or "record.wav") or "record.wav"
    elif recorded and recorded.filename:
        sample = recorded.read()
        filename = secure_filename(recorded.filename) or "record.wav"
    elif upload and upload.filename:
        sample = upload.read()
        filename = secure_filename(upload.filename) or "upload.wav"
    if not sample:
        flash("Ajoute un enregistrement (Stop) ou un fichier WAV/MP3 avant de créer la voix.", "error")
        return redirect(url_for("admin_extra.voice_new"))
    if len(sample) < 1000:
        flash("L'échantillon audio est trop court (enregistre au moins quelques secondes).", "error")
        return redirect(url_for("admin_extra.voice_new"))

    db = load_db()
    existing = {item.get("slug") for item in db.get("voices") or []}
    slug = tts_mistral.ensure_unique_slug(name, existing)
    try:
        sample_path = tts_mistral.save_sample(slug, sample, filename)
        created = tts_mistral.create_cloned_voice(name, sample, os.path.basename(sample_path))
        meta = {
            "slug": slug,
            "name": name,
            "voice_id": created["voice_id"],
            "created_at": created["created_at"],
            "expires_at": created.get("expires_at"),
            "consent": True,
            "sample_file": os.path.basename(sample_path),
            "kind": "custom",
        }
        tts_mistral.register_voice_meta(meta)
        tts_mistral.set_active_voice(slug)
        tts_mistral.generate_all(slug)
        flash("Voix « {} » créée. Génération audio en cours.".format(name), "ok")
        return redirect(url_for("admin_extra.voice_detail", slug=slug))
    except Exception as exc:  # noqa: BLE001
        flash("Erreur Mistral : {}".format(exc), "error")
        return redirect(url_for("admin_extra.voice_new"))


def _record_slug(db):
    slug = active_slug(db) or DEFAULT_VOICE_SLUG
    known = {item.get("slug") for item in db.get("voices") or []}
    known.add(DEFAULT_VOICE_SLUG)
    if slug not in known:
        return DEFAULT_VOICE_SLUG
    return slug


def _record_voice_name(db, slug):
    if slug == DEFAULT_VOICE_SLUG:
        return "Défaut (Marie)"
    for item in db.get("voices") or []:
        if item.get("slug") == slug:
            return item.get("name") or slug
    return slug


@admin_bp.route("/admin/voix/enregistrer", methods=["GET", "POST"])
def voice_record():
    db = load_db()
    slug = _record_slug(db)
    if request.method == "POST":
        item_id = (request.form.get("item_id") or "").strip()
        upload = request.files.get("audio")
        audio = upload.read() if upload else b""
        try:
            meta = tts_mistral.save_manual_take(slug, item_id, audio, db=db)
        except KeyError:
            return jsonify({"ok": False, "error": "Phrase inconnue."}), 400
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        return jsonify({
            "ok": True,
            "id": item_id,
            "url": "/static/audio/voices/{}/{}?v={}".format(slug, meta["file"], stamp),
            "duration": meta["duration"],
        })
    sections = tts_mistral.recording_lines(slug, db)
    done = sum(section["done"] for section in sections)
    total = sum(section["total"] for section in sections)
    return render_template(
        "admin_voice_record.html",
        voice_name=_record_voice_name(db, slug),
        slug=slug,
        sections=sections,
        done=done,
        total=total,
    )


@admin_bp.route("/admin/voix/<slug>")
def voice_detail(slug):
    db = load_db()
    meta = next((item for item in db.get("voices") or [] if item.get("slug") == slug), None)
    if not meta and slug != DEFAULT_VOICE_SLUG:
        flash("Voix introuvable.", "error")
        return redirect(url_for("admin_extra.voices"))
    if not meta:
        meta = {
            "slug": DEFAULT_VOICE_SLUG,
            "name": "Défaut (Marie)",
            "voice_id": "voice_592",
            "kind": "preset",
        }
    progress = tts_mistral.progress_for(slug, db)
    # Si la génération a été coupée (redémarrage serveur), on la relance.
    if (
        tts_mistral.mistral_configured()
        and progress["ok"] < progress["total"]
        and not progress.get("running")
        and request.args.get("norestart") != "1"
    ):
        tts_mistral.generate_all(slug, only_missing=True)
        progress = tts_mistral.progress_for(slug, db)
    items = tts_mistral.list_generation_items(db)
    manifest = tts_mistral.read_manifest(slug)
    stored = manifest.get("items") or {}
    rows = []
    for item in items:
        entry = stored.get(item["id"]) or {}
        rows.append({
            **item,
            "status": entry.get("status"),
            "stored_text": entry.get("text"),
            "carrier_text": entry.get("carrier_text"),
            "error": entry.get("error"),
        })
    active = (db.get("voice_settings") or {}).get("active") == slug
    return render_template(
        "admin_voice_detail.html",
        voice=meta,
        rows=rows,
        progress=progress,
        active=active,
        mistral_ok=tts_mistral.mistral_configured(),
    )


@admin_bp.route("/admin/api/voices/<slug>/status")
def voice_status(slug):
    return jsonify(tts_mistral.progress_for(slug))


@admin_bp.route("/admin/voix/<slug>/activer", methods=["POST"])
def voice_activate(slug):
    tts_mistral.set_active_voice(slug)
    flash("Voix active : {}".format(slug), "ok")
    return redirect(url_for("admin_extra.voices"))


@admin_bp.route("/admin/voix/<slug>/regenerer", methods=["POST"])
def voice_regen(slug):
    if not tts_mistral.mistral_configured():
        flash("Clé Mistral absente.", "error")
        return redirect(url_for("admin_extra.voice_detail", slug=slug))
    only_changed = request.form.get("only_changed") == "1"
    tts_mistral.generate_all(slug, only_missing=only_changed)
    flash("Régénération lancée ({}).".format("ce qui a changé" if only_changed else "tout"), "ok")
    return redirect(url_for("admin_extra.voice_detail", slug=slug))


@admin_bp.route("/admin/voix/<slug>/supprimer", methods=["POST"])
def voice_delete(slug):
    if slug == DEFAULT_VOICE_SLUG:
        flash("La voix par défaut ne se supprime pas.", "error")
        return redirect(url_for("admin_extra.voices"))
    tts_mistral.delete_voice(slug)
    flash("Voix supprimée.", "ok")
    return redirect(url_for("admin_extra.voices"))


@admin_bp.route("/admin/voix/<slug>/item/<path:item_id>/regenerer", methods=["POST"])
def voice_regen_item(slug, item_id):
    if not tts_mistral.mistral_configured():
        flash("Clé Mistral absente.", "error")
        return redirect(url_for("admin_extra.voice_detail", slug=slug))
    text = (request.form.get("text") or "").strip() or None
    try:
        tts_mistral.generate_item(slug, item_id, text=text)
        flash("Fichier régénéré.", "ok")
    except Exception as exc:  # noqa: BLE001
        flash("Échec : {}".format(exc), "error")
    return redirect(url_for("admin_extra.voice_detail", slug=slug))


@admin_bp.route("/admin/voix/defaut", methods=["POST"])
def voice_default():
    if not tts_mistral.mistral_configured():
        flash("Clé Mistral absente.", "error")
        return redirect(url_for("admin_extra.voices"))
    tts_mistral.start_default_voice_generation()
    flash("Génération de la voix par défaut lancée.", "ok")
    return redirect(url_for("admin_extra.voice_detail", slug=DEFAULT_VOICE_SLUG))


@admin_bp.route("/admin/paliers")
def paliers():
    db = load_db()
    state = mots_state(db)
    words = words_for(db, "Tout")
    return render_template(
        "admin_paliers.html",
        state=state,
        words=words,
        paliers=PALIER_ORDER,
        palier_defs=PALIERS,
    )


@admin_bp.route("/admin/paliers/lock", methods=["POST"])
def paliers_lock():
    locked = request.form.get("locked") == "on"
    palier = request.form.get("palier") or "1a"
    if palier not in PALIER_ORDER:
        palier = "1a"

    def mutate(db):
        state = mots_state(db)
        state["locked"] = locked
        state["palier"] = palier
        if locked:
            state["window"] = []
        db["mots"] = state

    update_db(mutate)
    flash("Progression mise à jour.", "ok")
    return redirect(url_for("admin_extra.paliers"))


_COMPTER_GENRES = {
    "regarde": "Regarde (la voix montre)",
    "repete": "Répète après moi",
    "donne": "Donne-moi (elle décide seule)",
    "montre": "Montre-moi (deux assiettes)",
}


@admin_bp.route("/admin/compter")
def compter_admin():
    state = compter_state(load_db())
    return render_template(
        "admin_compter.html",
        state=state,
        genres=_COMPTER_GENRES,
        sensibilites=SENSIBILITES,
        knower_max=COMPTER_MAX,
        reussites=COMPTER_REUSSITES,
        fenetre=COMPTER_FENETRE,
    )


@admin_bp.route("/admin/compter/lock", methods=["POST"])
def compter_lock():
    locked = request.form.get("locked") == "on"
    micro = request.form.get("micro") == "on"
    sensibilite = request.form.get("sensibilite")
    try:
        knower = int(request.form.get("knower") or 0)
    except (TypeError, ValueError):
        knower = 0
    knower = max(0, min(COMPTER_MAX, knower))

    def mutate(db):
        state = compter_state(db)
        state["locked"] = locked
        if state["knower"] != knower:
            state["knower"] = knower
            state["window"] = []
        state["micro"] = micro
        state["sensibilite"] = sensibilite
        db["compter"] = normalize_compter(state)

    update_db(mutate)
    flash("Progression du comptage mise à jour.", "ok")
    return redirect(url_for("admin_extra.compter_admin"))


@admin_bp.route("/admin/journal")
def journal():
    day = request.args.get("day") or datetime.now().strftime("%Y-%m-%d")
    path = os.path.join(logs_clicks_dir(), day + ".jsonl")
    events = []
    if os.path.isfile(path):
        with open(path, "r", encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    pages = {}
    games = {}
    clicks = 0
    empty = 0
    sessions = {}
    for event in events:
        page = event.get("page") or "?"
        game = event.get("game") or ""
        pages[page] = pages.get(page, 0) + 1
        if game:
            games[game] = games.get(game, 0) + 1
        if event.get("type") == "click":
            clicks += 1
            if event.get("interactive") is False:
                empty += 1
        sid = event.get("session_id") or ""
        if sid:
            sessions.setdefault(sid, []).append(event.get("ts") or event.get("server_ts") or "")
    session_stats = []
    for sid, stamps in sessions.items():
        stamps = [item for item in stamps if item]
        session_stats.append({
            "id": sid[:8],
            "events": len(stamps),
            "first": min(stamps) if stamps else "",
            "last": max(stamps) if stamps else "",
        })
    available = []
    folder = logs_clicks_dir()
    if os.path.isdir(folder):
        available = sorted(
            (name[:-6] for name in os.listdir(folder) if name.endswith(".jsonl")),
            reverse=True,
        )
    return render_template(
        "admin_journal.html",
        day=day,
        available=available,
        pages=sorted(pages.items(), key=lambda item: (-item[1], item[0])),
        games=sorted(games.items(), key=lambda item: (-item[1], item[0])),
        clicks=clicks,
        empty=empty,
        empty_ratio=(round(100 * empty / clicks, 1) if clicks else 0),
        sessions=session_stats,
        has_file=os.path.isfile(path),
    )


@admin_bp.route("/admin/journal/download")
def journal_download():
    day = request.args.get("day") or datetime.now().strftime("%Y-%m-%d")
    folder = logs_clicks_dir()
    filename = day + ".jsonl"
    path = os.path.join(folder, filename)
    if not os.path.isfile(path):
        flash("Aucun journal pour ce jour.", "error")
        return redirect(url_for("admin_extra.journal", day=day))
    from flask import send_from_directory
    return send_from_directory(folder, filename, as_attachment=True)
