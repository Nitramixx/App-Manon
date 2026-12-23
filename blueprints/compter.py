"""Activité Compter. La progression vit dans database.json, clé compter."""

import random

from flask import Blueprint, jsonify, render_template, request

from services.audio_catalog import active_slug
from services.compter import (
    THEMES,
    apply_result,
    compter_state,
    plan_session,
    proches,
)
from services.storage import load_db, update_db
from services.voix_famille import voix_pour_compter

compter_bp = Blueprint("compter", __name__)


@compter_bp.route("/compter")
def play():
    choix = proches(load_db())
    return render_template(
        "compter_play.html",
        themes=THEMES,
        proche=random.choice(choix) if choix else None,
    )


@compter_bp.route("/compter/api/seance")
def seance():
    db = load_db()
    theme = request.args.get("theme") or ""
    # Mamie a faim : c'est Mamie qui parle, ou la voix habituelle, mais pas quelqu'un d'autre.
    voix = voix_pour_compter(request.args.get("prenom") if theme == "famille" else None)
    return jsonify(plan_session(compter_state(db), theme, active_slug(db), voix=voix))


@compter_bp.route("/compter/api/resultat", methods=["POST"])
def resultat():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        payload = {}
    holder = {}

    def mutate(db):
        db["compter"], holder["info"] = apply_result(
            compter_state(db),
            payload.get("n"),
            payload.get("kind"),
            payload.get("premier"),
            payload.get("aide"),
            payload.get("repetes"),
            payload.get("attendus"),
        )

    update_db(mutate)
    return jsonify({"ok": True, **holder["info"]})
