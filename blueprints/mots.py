"""Niveaux de l'activité Écriture. Pas une deuxième activité."""

from flask import Blueprint, jsonify, redirect, request

from services.mots_flow import apply_result, build_tour
from services.storage import load_db

mots_bp = Blueprint("mots", __name__)


@mots_bp.route("/mots")
def play():
    return redirect("/writing")


@mots_bp.route("/writing/api/tour/<category>")
def tour(category):
    return jsonify(build_tour(load_db(), category))


@mots_bp.route("/mots/api/tour")
def tour_alias():
    return tour("Tout")


@mots_bp.route("/mots/api/resultat", methods=["POST"])
def resultat_alias():
    return resultat("Tout")


@mots_bp.route("/writing/api/resultat/<category>", methods=["POST"])
def resultat(category):
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        payload = {}
    body = apply_result(
        payload.get("mot"),
        payload.get("erreurs"),
        payload.get("aide"),
        payload.get("duree"),
        category,
    )
    return jsonify(body)
