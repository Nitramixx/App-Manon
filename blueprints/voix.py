"""Catalogue des phrases dites par l'app (accueil, menus, consignes, réussites).

Les pages lisent `/api/voix` une fois, puis jouent les fichiers déjà générés.
Aucun appel réseau vers l'extérieur : si un fichier manque, le navigateur
parle lui-même avec le texte (static/js/voix.js).
"""

from flask import Blueprint, jsonify

from services.audio_catalog import active_slug, resolve_audio
from services.catalog import phrases
from services.personnes import prenoms_distincts, voix_id
from services.storage import load_db
from services.voix_famille import url_prise

voix_bp = Blueprint("voix", __name__)


def phrases_catalogue(db):
    slug = active_slug(db)
    catalogue = {}
    for item in phrases():
        catalogue[item["id"]] = {
            "text": item["text"],
            "url": resolve_audio("phrases/" + item["id"], slug),
        }
    return catalogue


@voix_bp.route("/api/voix")
def api_voix():
    try:
        db = load_db()
    except (OSError, ValueError):
        db = {}
    slug = active_slug(db)
    prenoms = {}
    for prenom in prenoms_distincts(db):
        prenoms[prenom] = {
            "text": prenom,
            "url": url_prise(prenom, "prenom") or resolve_audio(voix_id(prenom), slug),
        }
    response = jsonify({"phrases": phrases_catalogue(db), "prenoms": prenoms})
    response.headers["Cache-Control"] = "no-store"
    return response
