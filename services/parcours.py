"""Accueil à trois portes : dernier jeu joué et bandeau « maintenant / ensuite ».

- « Jeux » relance toujours le dernier jeu joué (jamais un jeu au hasard).
- Le dernier jeu est gardé dans database.json, clé `dernier_jeu` : {"cle", "detail"}.
  `detail` = id de la photo (puzzle) ou nom de l'album (memory).
"""

from services.storage import load_db, update_db

# Ordre du menu des jeux : places fixes, les préférés de Manon d'abord.
# `icone` = fichier de static/uploads/icones ; `emoji` sert s'il manque.
JEUX = (
    {"cle": "ballons", "nom": "Ballons", "icone": "BALLON.png", "emoji": "🎈"},
    {"cle": "puzzle", "nom": "Puzzle", "icone": "Puzzle.png", "emoji": "🧩"},
    {"cle": "chat", "nom": "Chat", "icone": "CHAT.png", "emoji": "🐱"},
    {"cle": "voiture", "nom": "Voiture", "icone": None, "emoji": "🚗"},
    {"cle": "memory", "nom": "Memory", "icone": "Memory.png", "emoji": "🧠"},
    {"cle": "cartes", "nom": "Cartes", "icone": None, "emoji": "🃏"},
    {"cle": "tri", "nom": "Trier", "icone": None, "emoji": "♥️♠️"},
    {"cle": "bulles", "nom": "Bulles", "icone": None, "emoji": "🫧"},
)
JEU_PAR_DEFAUT = "ballons"

# Jeux autonomes du dossier games/ : dossier -> clé.
DOSSIERS = {
    "ballons": "ballons",
    "chat": "chat",
    "voiture": "voiture",
    "solitaire": "cartes",
    "tri": "tri",
}

# Une activité reste « maintenant » jusqu'à la suivante, sa validation, ou 3 h.
DUREE_MAX_MINUTES = 180


def jeu(cle):
    return next((item for item in JEUX if item["cle"] == cle), None)


def noter_jeu(cle, detail=None):
    """Retient le jeu ouvert. N'écrit que s'il a changé ; ne bloque jamais le jeu."""
    if jeu(cle) is None:
        return
    entree = {"cle": cle, "detail": detail}
    try:
        if load_db().get("dernier_jeu") == entree:
            return
        update_db(lambda db: db.__setitem__("dernier_jeu", entree))
    except (OSError, ValueError):
        pass


def noter_fichier(filename):
    """« ballons/index.html » : la page d'un jeu autonome vient d'être ouverte."""
    dossier, _, page = str(filename or "").replace("\\", "/").partition("/")
    if page == "index.html" and dossier in DOSSIERS:
        noter_jeu(DOSSIERS[dossier])


def dernier_jeu(db):
    """(jeu, detail) à relancer. Photo ou album supprimé : detail vaut None."""
    entree = db.get("dernier_jeu")
    entree = entree if isinstance(entree, dict) else {}
    trouve = jeu(entree.get("cle"))
    if trouve is None:
        return jeu(JEU_PAR_DEFAUT), None
    detail = entree.get("detail")
    photos = db.get("photo") or []
    if trouve["cle"] == "puzzle" and not any(p.get("id") == detail for p in photos):
        detail = None
    if trouve["cle"] == "memory" and not any(detail in (p.get("tags") or []) for p in photos):
        detail = None
    return trouve, detail


def photos_puzzle(db):
    """Les photos proposées au puzzle : celles qui portent le tag « Puzzle »."""
    return [p for p in db.get("photo") or []
            if any(str(tag).lower() == "puzzle" for tag in p.get("tags") or [])]


def puzzle_suivant(db, photo_id):
    """« Encore » après un puzzle : la photo suivante, puis on reprend au début."""
    ids = [p.get("id") for p in photos_puzzle(db)]
    if not ids:
        return photo_id
    if photo_id not in ids:
        return ids[0]
    return ids[(ids.index(photo_id) + 1) % len(ids)]


def _minutes(heure):
    try:
        heures, minutes = str(heure).split(":")[:2]
        return int(heures) * 60 + int(minutes)
    except (TypeError, ValueError):
        return None


def maintenant_ensuite(taches, faites, now):
    """Bandeau de l'accueil, d'après l'heure. Renvoie (maintenant, ensuite), None si rien."""
    minute = now.hour * 60 + now.minute
    datees = sorted(((_minutes(t.get("time")), t) for t in taches
                     if _minutes(t.get("time")) is not None), key=lambda item: item[0])
    passees = [item for item in datees if item[0] <= minute]
    a_venir = [t for debut, t in datees if debut > minute and t.get("unique_id") not in faites]
    maintenant = None
    if passees:
        debut, tache = passees[-1]
        if minute - debut < DUREE_MAX_MINUTES and tache.get("unique_id") not in faites:
            maintenant = tache
    return maintenant, (a_venir[0] if a_venir else None)
