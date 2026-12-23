"""Ma famille : les proches de Manon flottent comme des bulles.

Un visage par prénom posé sur les photos (ou par proche qui a envoyé des vocaux ou sa
photo de profil).
Toucher un visage fait dire « C'est Mamie ! » ; de temps en temps un visage
grossit et dit « Coucou Manon ! » avec sa propre voix si elle existe. Le dernier
message vocal de la personne, une fois écouté, se rejoue après son prénom.
"""

from flask import Blueprint, jsonify, render_template

from blueprints.personnes import _photo_src, visage_de
from services.courrier import dernier_vocal, visages
from services.personnes import _key, prenoms_distincts
from services.storage import load_db
from services.voix_famille import prenoms_enregistres, url_prise

famille_bp = Blueprint("famille", __name__)

MAX_VISAGES = 40


def proches(db):
    """[{nom, photo, coucou, message}] : un par personne, photo = celle qu'elle a choisie, sinon une de l'album."""
    noms = {}
    for nom in prenoms_distincts(db):
        noms.setdefault(_key(nom), nom)
    for nom in prenoms_enregistres():
        noms.setdefault(_key(nom), nom)
    for key, visage in visages(db).items():
        noms.setdefault(key, visage["nom"])
    liste = []
    for key in sorted(noms):
        nom = noms[key]
        vocal = dernier_vocal(db, nom)
        liste.append({
            "nom": nom,
            "photo": visage_de(db, nom),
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
