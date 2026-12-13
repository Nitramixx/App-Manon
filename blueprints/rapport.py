"""Admin : aperçu du rapport hebdomadaire et envoi immédiat (pour tester)."""

from flask import Blueprint, flash, redirect, render_template, url_for

from services import rapport
from services.storage import load_db

rapport_bp = Blueprint("rapport", __name__)


@rapport_bp.route("/admin/rapport")
def apercu():
    db = load_db()
    chiffres, sujet, texte, corps = rapport.construire(db=db)
    weekly = db.get("weekly_report") if isinstance(db.get("weekly_report"), dict) else {}
    return render_template(
        "admin_rapport.html",
        sujet=sujet,
        corps=corps,
        last_sent=weekly.get("last_sent"),
        manque=rapport.config_smtp()[3],
    )


@rapport_bp.route("/admin/rapport/envoyer", methods=["POST"])
def envoyer():
    ok, message = rapport.envoyer_maintenant()
    flash(message if ok else "Échec : " + message, "ok" if ok else "error")
    return redirect(url_for("rapport.apercu"))
