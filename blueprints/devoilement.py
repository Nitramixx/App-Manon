"""Admin : préparer la nouvelle version en cachette, puis la dévoiler à Manon."""

from flask import Blueprint, flash, g, jsonify, redirect, render_template, request, url_for

from services import devoilement

devoilement_bp = Blueprint("devoilement", __name__)

# Les pages et adresses qui enregistrent ce que fait Manon. Pendant la préparation, c'est
# Martin qui essaie : elles répondent normalement, mais rien n'est gardé.
# Une nouvelle route de jeu qui enregistre doit être ajoutée ici (tests/test_devoilement.py le vérifie).
ROUTES_DE_MANON = {
    "api_ballons_best",
    "api_bubble_best",
    "api_puzzle_resultat",
    "api_voiture_best",
    "compter.resultat",
    "courrier.marquer",
    "jeux_bubble",
    "manon_logger.api_log",
    "memory_game",
    "mots.resultat",
    "mots.resultat_alias",
    "planning_validate",
    "puzzle_game",
    "serve_game",
}


@devoilement_bp.before_app_request
def _proteger():
    if not devoilement.en_preparation():
        return None
    endpoint = request.endpoint or ""
    if devoilement.phase() == "a_preparer" and endpoint != "static" and not endpoint.startswith("devoilement."):
        return redirect(url_for("devoilement.page"))
    if endpoint in ROUTES_DE_MANON:
        g.essai = True
        if endpoint == "manon_logger.api_log":
            return jsonify({"ok": True, "stored": 0, "skipped": 0})
        if endpoint == "courrier.marquer":
            return jsonify({"ok": True})
    return None


@devoilement_bp.app_context_processor
def _bandeau():
    return {"preparation": devoilement.en_preparation()}


@devoilement_bp.route("/admin/devoiler")
def page():
    phase = devoilement.phase()
    etat = devoilement.lire_etat()
    return render_template(
        "admin_devoilement.html",
        phase=phase,
        etat=etat,
        copie=devoilement.copie_en_cours(),
        candidats=devoilement.candidats() if phase == "a_preparer" else [],
        souci=devoilement.verifier(etat.get("ancien")) if phase == "preparation" else "",
    )


@devoilement_bp.route("/admin/devoiler/copie")
def copie():
    return jsonify(devoilement.copie_en_cours())


def _faire(action, message):
    try:
        action()
        flash(message, "ok")
    except ValueError as exc:
        flash(str(exc), "error")
    return redirect(url_for("devoilement.page"))


@devoilement_bp.route("/admin/devoiler/preparer", methods=["POST"])
def preparer():
    return _faire(lambda: devoilement.preparer(request.form.get("dossier")),
                  "La copie a commencé. Manon peut continuer à jouer.")


@devoilement_bp.route("/admin/devoiler/sans-ancienne", methods=["POST"])
def sans_ancienne():
    from app import DEFAULT_DB
    return _faire(lambda: devoilement.commencer_sans_ancienne(DEFAULT_DB),
                  "C'est noté. Ferme l'app et relance-la.")


@devoilement_bp.route("/admin/devoiler/maintenant", methods=["POST"])
def maintenant():
    def action():
        if request.form.get("sur") != "on":
            raise ValueError("Coche la case avant d'appuyer sur le bouton.")
        devoilement.devoiler()
    return _faire(action, "C'est dévoilé !")


@devoilement_bp.route("/admin/devoiler/annuler", methods=["POST"])
def annuler():
    return _faire(devoilement.annuler, "Manon retrouvera l'ancienne version au prochain lancement.")
