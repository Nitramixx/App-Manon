"""Ma famille : les proches de Manon flottent comme des bulles.

Un visage par prénom posé sur les photos (ou par proche qui a envoyé des vocaux).
Toucher un visage fait dire « C'est Mamie ! » ; de temps en temps un visage
grossit et dit « Coucou Manon ! » avec sa propre voix si elle existe. Le dernier
message vocal de la personne, une fois écouté, se rejoue après son prénom.
"""

from flask import Blueprint, jsonify, render_template

from blueprints.personnes import _photo_src
from services.courrier import dernier_vocal
from services.personnes import _key, photos_with_person, prenoms_distincts
from services.storage import load_db
from services.voix_famille import prenoms_enregistres, url_prise

famille_bp = Blueprint("famille", __name__)

MAX_VISAGES = 40


def proches(db):
    """[{nom, photo, coucou, message}] : un par personne, photo = la première où elle figure."""
    noms = {}
    for nom in prenoms_distincts(db):
        noms.setdefault(_key(nom), nom)
    for nom in prenoms_enregistres():
        noms.setdefault(_key(nom), nom)
    liste = []
    for key in sorted(noms):
        nom = noms[key]
        photo = ""
        for item in photos_with_person(db, nom):
            photo = _photo_src(item)
            if photo:
                break
        vocal = dernier_vocal(db, nom)
        liste.append({
            "nom": nom,
            "photo": photo,
            "coucou": url_prise(nom, "coucou") or "",
            "message": {"url": _photo_src(vocal), "duree": vocal.get("duree") or 0} if vocal else None,
        })
    return liste[:MAX_VISAGES]


@famille_bp.route("/famille")
def famille():
    try:
        db = load_db()
    except (OSError, ValueError):
        db = {}
    return render_template("famille.html", proches=proches(db))


@famille_bp.route("/api/famille")
def api_famille():
    """Les proches pour les bulles de l'accueil."""
    try:
        db = load_db()
    except (OSError, ValueError):
        db = {}
    response = jsonify(proches(db))
    response.headers["Cache-Control"] = "no-store"
    return response
