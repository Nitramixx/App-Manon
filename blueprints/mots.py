"""Exercice Mots. Les fichiers audio manquants sont remplacés par la voix du navigateur."""

from flask import Blueprint, jsonify, render_template, request

from services.mots_flow import apply_result, build_tour
from services.storage import load_db

mots_bp = Blueprint("mots", __name__)


@mots_bp.route("/mots")
def play():
    return render_template("mots_play.html")


@mots_bp.route("/mots/api/tour")
def tour():
    return jsonify(build_tour(load_db()))


@mots_bp.route("/mots/api/resultat", methods=["POST"])
def resultat():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        payload = {}
    body = apply_result(
        payload.get("mot"),
        payload.get("erreurs"),
        payload.get("aide"),
        payload.get("duree"),
    )
    return jsonify(body)
