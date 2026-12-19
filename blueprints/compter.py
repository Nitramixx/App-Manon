"""Activité Compter. La progression vit dans database.json, clé compter."""

from flask import Blueprint, jsonify, render_template, request

from services.audio_catalog import active_slug
from services.compter import (
    THEMES,
    apply_result,
    compter_state,
    photo_choices,
    plan_session,
    target_number,
)
from services.storage import load_db, update_db

compter_bp = Blueprint("compter", __name__)


@compter_bp.route("/compter")
def play():
    db = load_db()
    photos = photo_choices(db)
    return render_template(
        "compter_play.html",
        themes=THEMES,
        photo=photos[0] if photos else "",
    )


@compter_bp.route("/compter/api/seance")
def seance():
    db = load_db()
    theme = request.args.get("theme") or "ballons"
    session = plan_session(
        compter_state(db),
        theme,
        photo_choices(db),
        active_slug(db),
    )
    return jsonify(session)


@compter_bp.route("/compter/api/resultat", methods=["POST"])
def resultat():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        payload = {}
    mastered = False

    def mutate(db):
        nonlocal mastered
        state, info = apply_result(
            compter_state(db),
            payload.get("n"),
            payload.get("kind"),
            payload.get("success"),
            payload.get("aide"),
            payload.get("review"),
        )
        mastered = info["mastered"]
        db["compter"] = state

    saved = update_db(mutate)
    state = compter_state(saved)
    return jsonify({
        "ok": True,
        "knower": state["knower"],
        "phase": state["phase"],
        "target": target_number(state["knower"]),
        "mastered": mastered,
    })
