"""Le courrier de Manon : photos, vidéos et vocaux reçus, cœur, et page d'admin des liens des proches."""

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from blueprints.famille import proches as visages
from blueprints.personnes import _photo_src
from services import courrier
from services.audio_catalog import active_slug, resolve_audio
from services.devoilement import en_preparation
from services.personnes import _key, prenoms_distincts
from services.storage import load_db
from services.voix_famille import ffmpeg_exe

courrier_bp = Blueprint("courrier", __name__)


def _phrase(db, item_id, texte):
    return {"text": texte, "url": resolve_audio(item_id, active_slug(db))}


def _annonce(db, lettre):
    nom, genre = lettre["envoi"]["de"], courrier.genre_de(lettre)
    return _phrase(db, courrier.voix_id(genre, nom), courrier.phrase_lettre(nom, genre))


def _visage(db, nom):
    return next((v["photo"] for v in visages(db) if _key(v["nom"]) == _key(nom)), "")


def _a_ouvrir(db):
    return courrier.non_vues(db, avec_essais=en_preparation())


# ---------- Manon ----------

@courrier_bp.route("/api/courrier")
def api_courrier():
    """La prochaine lettre à ouvrir, pour la bulle de l'accueil et de Ma famille."""
    try:
        db = load_db()
    except (OSError, ValueError):
        db = {}
    lettres = _a_ouvrir(db)
    lettre = None
    if lettres:
        nom = lettres[0]["envoi"]["de"]
        lettre = {
            "id": lettres[0]["envoi"]["id"],
            "genre": courrier.genre_de(lettres[0]),
            "de": nom,
            "visage": _visage(db, nom),
            "url": url_for("courrier.ouvrir", envoi_id=lettres[0]["envoi"]["id"]),
            "voix": _annonce(db, lettres[0]),
        }
    reponse = jsonify({"lettre": lettre})
    reponse.headers["Cache-Control"] = "no-store"
    return reponse


@courrier_bp.route("/courrier/<envoi_id>")
def ouvrir(envoi_id):
    # Ouverte, donc lue : même si la vidéo ne démarre pas, la bulle ne revient pas.
    # Pendant la préparation, c'est Martin qui lit : Manon aura quand même tout à découvrir.
    if en_preparation():
        lettre = courrier.noter_essai(envoi_id)
    else:
        lettre = courrier.marquer(envoi_id, "vu")
    if not lettre:
        return redirect(url_for("index"))
    db = load_db()
    nom = lettre["envoi"]["de"]
    suivante = next(iter(_a_ouvrir(db)), None)
    return render_template(
        "courrier.html",
        lettre=lettre,
        genre=courrier.genre_de(lettre),
        src=_photo_src(lettre),
        nom=nom,
        visage=_visage(db, nom),
        suivante=suivante,
        famille=[v["photo"] for v in visages(db) if v["photo"]][:3],
        voix_coeur=_phrase(db, courrier.voix_id("coeur", nom), courrier.phrase_coeur(nom)),
    )


@courrier_bp.route("/api/courrier/<envoi_id>/<any(vu, coeur):quoi>", methods=["POST"])
def marquer(envoi_id, quoi):
    if not courrier.marquer(envoi_id, quoi):
        return jsonify({"ok": False}), 404
    return jsonify({"ok": True})


# ---------- Admin ----------

@courrier_bp.route("/admin/courrier")
def admin_courrier():
    db = load_db()
    url, _cle, manque = courrier.config()
    liste = courrier.proches(db)
    deja = {_key(p["nom"]) for p in liste}
    choisies = courrier.visages(db)
    lettres = sorted(courrier.recues(db), key=lambda p: p["envoi"].get("date") or 0, reverse=True)
    return render_template(
        "admin_courrier.html",
        manque=manque,
        etat=courrier.etat(),
        heic_ok=courrier.HEIC_OK,
        a_publier=(db.get("courrier") or {}).get("a_publier"),
        proches=[dict(p, lien="" if "FAMILLE_URL" in manque else courrier.lien(p),
                      visage=_photo_src(choisies.get(_key(p["nom"])))) for p in liste],
        idees=[nom for nom in prenoms_distincts(db) if _key(nom) not in deja],
        ffmpeg_ok=bool(ffmpeg_exe()),
        lettres=[dict(p, src=_photo_src(p), genre=courrier.genre_de(p)) for p in lettres],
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
        courrier.generer_voix()
    return _retour(action, "Lien créé. Copie-le et envoie-le à cette personne.")


@courrier_bp.route("/admin/courrier/proche/<pid>/<any(lien, retirer, visage):quoi>", methods=["POST"])
def changer_proche(pid, quoi):
    if quoi == "lien":
        return _retour(lambda: courrier.nouveau_lien(pid), "Nouveau lien créé. L'ancien ne marche plus.")
    if quoi == "visage":
        nom = next((p["nom"] for p in courrier.proches(load_db()) if p["pid"] == pid), "")
        return _retour(lambda: courrier.retirer_visage(nom), "Photo de profil retirée.")
    return _retour(lambda: courrier.retirer_proche(pid), "Lien coupé. Ce qui est déjà arrivé reste.")


@courrier_bp.route("/admin/courrier/envoi/<envoi_id>/retirer", methods=["POST"])
def retirer(envoi_id):
    if not courrier.retirer_lettre(envoi_id):
        abort(404)
    flash("Retiré de l'app, du PC et de Cloudflare.", "ok")
    return redirect(url_for("courrier.admin_courrier"))


@courrier_bp.route("/admin/courrier/relever", methods=["POST"])
def relever():
    ok, message = courrier.relever()
    flash(message, "ok" if ok else "error")
    return redirect(url_for("courrier.admin_courrier"))
