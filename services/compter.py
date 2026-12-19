"""Compter : un nombre à la fois, du regard jusqu'à « donne-moi N ».

Séance courte, objets identiques, consigne dite avant l'image.
Aucune séance ne se termine sur un échec : le dernier essai est une révision.
"""

import os
import random
from datetime import datetime
from urllib.parse import quote

from config_ia import BASE_DIR, COMPTER_ADVANCE, COMPTER_HELP_BACK, COMPTER_MAX, COMPTER_SESSION
from services.audio_catalog import resolve_audio


PHASES = ("voir", "compter", "donne", "sonde")
THEMES = (
    {"id": "ballons", "label": "BALLONS", "emoji": "🎈"},
    {"id": "etoiles", "label": "ETOILES", "emoji": "⭐"},
    {"id": "chats", "label": "CHATS", "emoji": "🐱"},
)
NUMERALS = {1: "un", 2: "deux", 3: "trois", 4: "quatre", 5: "cinq"}
_EMOJI = {item["id"]: item["emoji"] for item in THEMES}


def compter_phrases():
    """Textes courts à générer dans la voix (« compter/ya-1 », etc.)."""
    rows = []
    for number, word in NUMERALS.items():
        rows.append(("n-{}".format(number), word.capitalize() + " !"))
        rows.append(("ya-{}".format(number), "Il y en a {} !".format(word)))
        rows.append(("donne-{}".format(number), "Donne-moi {} !".format(word)))
        rows.append(("cest-{}".format(number), "C'est {} !".format(word)))
        rows.append(("bien-{}".format(number), "C'est bien, il y en a {} !".format(word)))
    rows.extend((
        ("on-compte", "On compte !"),
        ("repete", "Répète après moi."),
        ("bravo", "Bravo Manon !"),
        ("encore", "Encore !"),
    ))
    return rows


def _clip(key, text, slug):
    return {"text": text, "url": resolve_audio("compter/" + key, slug)}


def _clips(slug):
    found = {key: _clip(key, text, slug) for key, text in compter_phrases()}
    return found


def target_number(knower):
    knower = _bound_knower(knower)
    if knower >= COMPTER_MAX:
        return COMPTER_MAX
    return knower + 1


def _bound_knower(value):
    try:
        knower = int(value)
    except (TypeError, ValueError):
        knower = 0
    return max(0, min(COMPTER_MAX, knower))


def normalize(raw):
    if not isinstance(raw, dict):
        raw = {}
    knower = _bound_knower(raw.get("knower"))
    phase = raw.get("phase") if raw.get("phase") in PHASES else "voir"
    if knower >= COMPTER_MAX:
        phase = "voir"
    window = []
    for item in raw.get("window") or []:
        if isinstance(item, dict):
            window.append({
                "success": bool(item.get("success")),
                "help_used": bool(item.get("help_used")),
            })
    recent = []
    for item in raw.get("recent") or []:
        if isinstance(item, dict):
            recent.append(dict(item))
    return {
        "knower": knower,
        "phase": phase,
        "window": window[-6:],
        "locked": bool(raw.get("locked")),
        "recent": recent[:20],
    }


def compter_state(db):
    raw = db.get("compter") if isinstance(db, dict) else None
    return normalize(raw)


def photo_choices(db, limit=8):
    """Photos de la famille d'abord. Une seule image est répétée dans un essai."""
    photos = db.get("photo") if isinstance(db, dict) else None
    if not isinstance(photos, list):
        return []
    family = []
    others = []
    for item in photos:
        if not isinstance(item, dict):
            continue
        path = str(item.get("path") or "").replace("\\", "/")
        if ".." in path or not path.startswith("static/photos/"):
            continue
        full = os.path.join(BASE_DIR, *path.split("/"))
        if not os.path.isfile(full):
            continue
        url = "/" + "/".join(quote(part) for part in path.split("/"))
        tags = [str(tag).lower() for tag in item.get("tags") or []]
        (family if "famille" in tags else others).append(url)
    return (family + others)[:limit]


def _face(theme, photos, rng):
    if theme == "photos" and photos:
        return {"kind": "photo", "src": rng.choice(photos), "emoji": "🎈"}
    emoji = _EMOJI.get(theme) or _EMOJI["ballons"]
    return {"kind": "emoji", "emoji": emoji, "src": ""}


def _trial(kind, number, prompt, review, face, clips):
    number = max(1, min(COMPTER_MAX, int(number)))
    pool = number
    if kind == "donne":
        pool = min(6, number + 2)
        if pool <= number:
            pool = number + 1
    if kind == "voir":
        intro = clips["ya-{}".format(number)]
    elif kind == "donne":
        intro = clips["donne-{}".format(number)]
    else:
        intro = clips["repete"]
    return {
        "kind": kind,
        "n": number,
        "pool": pool,
        "prompt": bool(prompt),
        "review": bool(review),
        "face": face,
        "lines": {
            "intro": intro,
            "counts": [clips["n-{}".format(i)] for i in range(1, number + 1)],
            "cardinal": clips["ya-{}".format(number)],
            "bien": clips["bien-{}".format(number)],
            "bravo": clips["bravo"],
            "encore": clips["encore"],
            "cest": [clips["cest-{}".format(i)] for i in range(1, number + 1)],
        },
    }


def _review(knower, rng, ending):
    if knower < 1:
        return 1, "voir"
    number = rng.randint(1, min(knower, COMPTER_MAX))
    return number, ("voir" if ending else "compter")


def plan_session(state, theme, photos, slug, rng=None):
    rng = rng or random.Random()
    state = normalize(state)
    theme = theme if theme in _EMOJI or theme == "photos" else "ballons"
    if theme == "photos" and not photos:
        theme = "ballons"
    face = _face(theme, photos, rng)
    clips = _clips(slug)
    knower = state["knower"]
    ceiling = knower >= COMPTER_MAX
    trials = []
    for step in range(COMPTER_SESSION):
        ending = step == COMPTER_SESSION - 1
        if ceiling or ending or (step == 0 and knower >= 1):
            number, kind = _review(knower, rng, ending)
            trials.append(_trial(kind, number, False, True, face, clips))
            continue
        phase = state["phase"]
        number = target_number(knower)
        if phase == "sonde":
            trials.append(_trial("donne", number, False, False, face, clips))
        elif phase == "donne":
            trials.append(_trial("donne", number, True, False, face, clips))
        elif phase == "compter":
            trials.append(_trial("compter", number, True, False, face, clips))
        else:
            trials.append(_trial("voir", number, False, False, face, clips))
    return {
        "knower": knower,
        "phase": state["phase"],
        "target": target_number(knower),
        "ceiling": ceiling,
        "theme": theme,
        "trials": trials,
    }


def _advance(state):
    phase = state["phase"]
    window = state["window"]
    if phase in ("voir", "compter", "donne"):
        successes = sum(1 for item in window if item["success"])
        if successes >= COMPTER_ADVANCE:
            state["phase"] = PHASES[PHASES.index(phase) + 1]
            state["window"] = []
            return True, False
        return False, False
    independents = sum(
        1 for item in window if item["success"] and not item["help_used"]
    )
    if independents >= COMPTER_ADVANCE:
        state["knower"] = min(COMPTER_MAX, state["knower"] + 1)
        state["phase"] = "voir"
        state["window"] = []
        return True, True
    tail = window[-COMPTER_HELP_BACK:]
    helped = len(tail) >= COMPTER_HELP_BACK and all(item["help_used"] for item in tail)
    if helped:
        state["phase"] = "donne"
        state["window"] = []
        return True, False
    return False, False


def apply_result(state, n, kind, success, help_used, review):
    """Met à jour le palier après un essai. Les révisions ne comptent pas."""
    state = normalize(state)
    try:
        number = int(n)
    except (TypeError, ValueError):
        number = 0
    kind = str(kind or "")
    success = bool(success)
    help_used = bool(help_used)
    review = bool(review)
    phase = state["phase"]
    state["recent"] = [{
        "n": number,
        "kind": kind,
        "phase": phase,
        "success": success,
        "aide": help_used,
        "review": review,
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
    }] + state["recent"][:19]

    info = {
        "changed": False,
        "mastered": False,
        "knower": state["knower"],
        "phase": phase,
    }
    if review or state["locked"] or state["knower"] >= COMPTER_MAX:
        return state, info

    expected_kind = "donne" if phase in ("donne", "sonde") else phase
    if number != target_number(state["knower"]) or kind != expected_kind:
        return state, info

    if phase in ("voir", "compter"):
        success = True
    if phase == "donne":
        help_used = True
    if phase == "sonde" and not success:
        help_used = True

    state["window"] = state["window"] + [{
        "success": success,
        "help_used": help_used,
    }]
    state["window"] = state["window"][-6:]
    changed, mastered = _advance(state)
    info["changed"] = changed
    info["mastered"] = mastered
    info["knower"] = state["knower"]
    info["phase"] = state["phase"]
    return state, info
