"""Le courrier de Manon : photos reçues, cœur, et page d'admin des liens des proches."""

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from blueprints.famille import proches as visages
from blueprints.personnes import _photo_src
from services import courrier
from services.audio_catalog import active_slug, resolve_audio
from services.personnes import _key, prenoms_distincts
from services.storage import load_db

courrier_bp = Blueprint("courrier", __name__)


def _phrase(db, item_id, texte):
    return {"text": texte, "url": resolve_audio(item_id, active_slug(db))}


def _visage(db, nom):
    return next((v["photo"] for v in visages(db) if _key(v["nom"]) == _key(nom)), "")


# ---------- Manon ----------

@courrier_bp.route("/api/courrier")
def api_courrier():
    """La prochaine lettre à ouvrir, pour la bulle de l'accueil et de Ma famille."""
    try:
        db = load_db()
    except (OSError, ValueError):
        db = {}
    lettres = courrier.non_vues(db)
    lettre = None
    if lettres:
        nom = lettres[0]["envoi"]["de"]
        lettre = {
            "id": lettres[0]["id"],
            "de": nom,
            "visage": _visage(db, nom),
            "url": url_for("courrier.ouvrir", photo_id=lettres[0]["id"]),
            "voix": _phrase(db, courrier.voix_id("lettre", nom), courrier.phrase_lettre(nom)),
        }
    reponse = jsonify({"lettre": lettre})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@courrier_bp.route("/courrier/<int:photo_id>")
def ouvrir(photo_id):
    db = load_db()
    photo = courrier.trouver(db, photo_id)
    if not photo:
        return redirect(url_for("index"))
    nom = photo["envoi"]["de"]
    suivante = next((p for p in courrier.non_vues(db) if p["id"] != photo_id), None)
    return render_template(
        "courrier.html",
        photo=photo,
        src=_photo_src(photo),
        nom=nom,
        visage=_visage(db, nom),
        suivante=suivante,
        voix_coeur=_phrase(db, courrier.voix_id("coeur", nom), courrier.phrase_coeur(nom)),
    )


@courrier_bp.route("/api/courrier/<int:photo_id>/<any(vu, coeur):quoi>", methods=["POST"])
def marquer(photo_id, quoi):
    if not courrier.marquer(photo_id, quoi):
        return jsonify({"ok": False}), 404
    return jsonify({"ok": True})


# ---------- Admin ----------

@courrier_bp.route("/admin/courrier")
def admin_courrier():
    db = load_db()
    url, _cle, manque = courrier.config()
    liste = courrier.proches(db)
    deja = {_key(p["nom"]) for p in liste}
    photos = sorted(courrier.recues(db), key=lambda p: p["envoi"].get("date") or 0, reverse=True)
    return render_template(
        "admin_courrier.html",
        manque=manque,
        etat=courrier.etat(),
        heic_ok=courrier.HEIC_OK,
        a_publier=(db.get("courrier") or {}).get("a_publier"),
        proches=[dict(p, lien="" if "FAMILLE_URL" in manque else courrier.lien(p)) for p in liste],
        idees=[nom for nom in prenoms_distincts(db) if _key(nom) not in deja],
        photos=[dict(p, src=_photo_src(p)) for p in photos],
    )


def _retour(action, message):
    try:
        action()
        flash(message, "ok")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("courrier.admin_courrier"))


@courrier_bp.route("/admin/courrier/proche", methods=["POST"])
def ajouter():
    def action():
        courrier.ajouter_proche(request.form.get("nom"), prenoms_distincts(load_db()))
        _generer_voix()
    return _retour(action, "Lien créé. Copie-le et envoie-le à cette personne.")


@courrier_bp.route("/admin/courrier/proche/<pid>/<any(lien, retirer):quoi>", methods=["POST"])
def changer_proche(pid, quoi):
    if quoi == "lien":
        return _retour(lambda: courrier.nouveau_lien(pid), "Nouveau lien créé. L'ancien ne marche plus.")
    return _retour(lambda: courrier.retirer_proche(pid), "Lien coupé. Les photos déjà reçues restent.")


@courrier_bp.route("/admin/courrier/photo/<int:photo_id>/retirer", methods=["POST"])
def retirer(photo_id):
    if not courrier.retirer_photo(photo_id):
        abort(404)
    flash("Photo retirée de l'app, du PC et de Cloudflare.", "ok")
    return redirect(url_for("courrier.admin_courrier"))


@courrier_bp.route("/admin/courrier/relever", methods=["POST"])
def relever():
    ok, message = courrier.relever()
    flash(message, "ok" if ok else "error")
    return redirect(url_for("courrier.admin_courrier"))


def _generer_voix():
    """« Mamie t'a envoyé une photo ! » avec la voix active, en arrière-plan."""
    from config_ia import DEFAULT_VOICE_SLUG
    from services import tts_mistral
    if tts_mistral.mistral_configured():
        tts_mistral.generate_all(active_slug(load_db()) or DEFAULT_VOICE_SLUG, only_missing=True)
