"""Admin : prénoms des personnes sur une photo."""

from flask import Blueprint, jsonify, request

from services.personnes import parse_prenoms
from services.storage import update_db

personnes_bp = Blueprint("personnes", __name__)


@personnes_bp.route("/api/photo/personnes", methods=["POST"])
def api_photo_personnes():
    payload = request.get_json(silent=True) or {}
    file_id = str(payload.get("file_id") or "")
    names = parse_prenoms(payload.get("personnes"))
    found = {}

    def mutate(db):
        for photo in db.get("photo") or []:
            if str(photo.get("id")) == file_id:
                if names:
                    photo["personnes"] = names
                else:
                    photo.pop("personnes", None)
                found["ok"] = True
                return

    update_db(mutate)
    if not found:
        return jsonify({"success": False, "error": "Photo introuvable"}), 404
    return jsonify({"success": True, "personnes": names})
