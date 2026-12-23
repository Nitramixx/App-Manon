"""Admin : les proches (lien, voix, photos), et les prénoms écrits sur chaque photo."""

from flask import Blueprint, jsonify, render_template, request

from services import courrier
from services.personnes import _key, parse_prenoms, personnes_de, photos_with_person, prenoms_distincts
from services.storage import load_db, update_db
from services.voix_famille import avancement, prenoms_enregistres, prises_de

personnes_bp = Blueprint("personnes", __name__)


def _photo_src(photo):
    path = str((photo or {}).get("path") or "").replace("\\", "/").lstrip("/")
    if not path.startswith("static/") or ".." in path.split("/"):
        return ""
    return "/" + path


def visage_de(db, nom):
    """La photo de profil choisie par la personne, sinon une photo de l'album."""
    photo = _photo_src(courrier.visages(db).get(_key(nom)))
    # Sans photo de profil : plutôt une photo où la personne est seule, le cadre est au centre.
    for item in sorted(photos_with_person(db, nom), key=lambda p: len(personnes_de(p))):
        photo = photo or _photo_src(item)
        if photo:
            break
    return photo


def _fiche(db, nom, proche, lien_pret):
    prises = prises_de(nom)
    return {
        "nom": nom,
        "pid": proche["pid"] if proche else "",
        "lien": courrier.lien(proche) if proche and lien_pret else "",
        "lien_possible": _key(nom) != "manon",      # c'est elle qui reçoit
        "visage": visage_de(db, nom),
        "visage_choisi": bool(courrier.visages(db).get(_key(nom))),
        "photos": [{"src": _photo_src(photo), "title": str(photo.get("title") or "")}
                   for photo in photos_with_person(db, nom)],
        "prises": prises,
        "groupes": avancement(prises),
    }


@personnes_bp.route("/admin/personnes")
def admin_personnes():
    """Une fiche par personne : son lien, sa voix, ses photos."""
    db = load_db()
    _url, _cle, manque = courrier.config()
    liens = {_key(p["nom"]): p for p in courrier.proches(db)}
    noms = {}
    for nom in ([p["nom"] for p in liens.values()] + prenoms_distincts(db) + prenoms_enregistres()
                + [visage["nom"] for visage in courrier.visages(db).values()]):
        noms.setdefault(_key(nom), nom)
    fiches = [_fiche(db, noms[cle], liens.get(cle), "FAMILLE_URL" not in manque) for cle in sorted(noms)]
    return render_template(
        "admin_personnes.html",
        avec_lien=[fiche for fiche in fiches if fiche["pid"]],
        sans_lien=[fiche for fiche in fiches if not fiche["pid"]],
        a_publier=(db.get("courrier") or {}).get("a_publier"),
        **courrier.sante(),
    )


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
