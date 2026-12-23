"""Admin : prénoms des personnes sur une photo, et leurs vocaux."""

from flask import Blueprint, flash, jsonify, render_template, request

from services.personnes import _key, parse_prenoms, personnes_de, photos_with_person, prenoms_distincts
from services.storage import load_db, update_db
from services.voix_famille import (
    LIGNES_COMPTER,
    compte_rendu,
    importer,
    lignes_affichees,
    prenoms_enregistres,
    prises_de,
    resume,
)

personnes_bp = Blueprint("personnes", __name__)


def _photo_src(photo):
    path = str((photo or {}).get("path") or "").replace("\\", "/").lstrip("/")
    if not path.startswith("static/") or ".." in path.split("/"):
        return ""
    return "/" + path


def _fiche(db, name):
    photos = []
    for photo in photos_with_person(db, name):
        photos.append({
            "src": _photo_src(photo),
            "title": str(photo.get("title") or ""),
        })
    return {
        "name": name,
        "photos": photos,
        "prises": prises_de(name),
        "rendu": compte_rendu(name),
    }


@personnes_bp.route("/admin/personnes")
def admin_personnes():
    db = load_db()
    by_key = {}
    for name in prenoms_distincts(db):
        by_key[_key(name)] = _fiche(db, name)
    for name in prenoms_enregistres():
        by_key.setdefault(_key(name), _fiche(db, name))
    people = [by_key[key] for key in sorted(by_key, key=lambda item: item)]
    return render_template(
        "admin_personnes.html",
        people=people,
        lignes=lignes_affichees(),
        total_compter=len(LIGNES_COMPTER),
    )


@personnes_bp.route("/admin/personnes/vocaux", methods=["POST"])
def importer_vocaux():
    uploads = request.files.getlist("vocaux")
    mtimes = request.form.getlist("mtime")
    chemins = request.form.getlist("chemin")
    entrees = []
    for index, upload in enumerate(uploads):
        if not upload or not upload.filename:
            continue
        entrees.append({
            "name": upload.filename,
            "chemin": chemins[index] if index < len(chemins) else upload.filename,
            "mtime": mtimes[index] if index < len(mtimes) else 0,
            "data": upload.read(),
        })
    try:
        resultats = importer(request.form.get("prenom"), entrees, prenoms_distincts(load_db()))
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    message = resume(resultats)
    flash(message)
    return jsonify({"success": True, "resume": message})


@personnes_bp.route("/admin/personnes/classer")
def classer():
    db = load_db()
    photos = []
    for photo in (db.get("photo") or []):
        if not isinstance(photo, dict):
            continue
        src = _photo_src(photo)
        if not src:
            continue
        photos.append({
            "id": photo.get("id"),
            "src": src,
            "title": str(photo.get("title") or ""),
            "personnes": personnes_de(photo),
        })
    return render_template(
        "admin_classer.html",
        photos=photos,
        connus=prenoms_distincts(db),
    )


@personnes_bp.route("/api/photo/personnes", methods=["POST"])
def api_photo_personnes():
    payload = request.get_json(silent=True) or {}
    file_id = str(payload.get("file_id") or "")
    db = load_db()
    names = parse_prenoms(payload.get("personnes"), prenoms_distincts(db))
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
