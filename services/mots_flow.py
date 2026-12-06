"""Prépare un tour de l'exercice et enregistre la progression."""

import random
from datetime import datetime

from config_ia import ALPHABET, COPY_LETTER_SOUND, LETTER_MODE, PALIER_ORDER, PALIERS, RECENT_WORDS
from services.audio_catalog import active_slug, resolve_audio
from services.catalog import (
    eligible_words,
    letter_pronunciations,
    phrases,
    word_slug,
    words_for,
)
from services.mots_board import build_positions
from services.progression import Attempt, next_state, word_succeeded
from services.storage import load_db, update_db


def mots_state(db):
    raw = db.get("mots") if isinstance(db, dict) else None
    if not isinstance(raw, dict):
        raw = {}
    palier = raw.get("palier") if raw.get("palier") in PALIER_ORDER else "1a"
    window = raw.get("window") if isinstance(raw.get("window"), list) else []
    recent = raw.get("recent") if isinstance(raw.get("recent"), list) else []
    return {
        "palier": palier,
        "locked": bool(raw.get("locked")),
        "window": window,
        "recent": recent[:RECENT_WORDS],
        "last_mot": str(raw.get("last_mot") or ""),
    }


def _speech(mot, letters):
    pronunciations = letter_pronunciations()
    return {
        "word": mot.lower(),
        "letters": {letter: pronunciations.get(letter, letter) for letter in letters},
        "phrases": {item["id"]: item["text"] for item in phrases()},
    }


def _tap_when():
    if LETTER_MODE != "phrase":
        return "always"
    return "copy_correct" if COPY_LETTER_SOUND else "never"


def _tap_audio(letter, slug):
    """Son quand Manon touche une lettre.

    Lettre seule : le même son que la consigne. Mode phrase : « lettres/ » dit
    « Il faut un … », donc seulement « touches/ » (« C'est un B. »), sans repli.
    """
    if LETTER_MODE == "phrase":
        return resolve_audio("touches/" + letter, slug) if COPY_LETTER_SOUND else None
    return resolve_audio("lettres/" + letter, slug)


def _audio(mot, letters, slug):
    unique = []
    for letter in letters:
        if letter not in unique:
            unique.append(letter)
    return {
        "word": resolve_audio("mots/" + word_slug(mot), slug),
        "letters": {letter: resolve_audio("lettres/" + letter, slug) for letter in unique},
        "taps": {letter: _tap_audio(letter, slug) for letter in ALPHABET},
        # Quand la lettre touchée parle : "always" (lettre seule), "copy_correct" (bonne lettre,
        # niveaux « recopier »), "never" (ni voix du navigateur non plus).
        "tap_when": _tap_when(),
        "phrases": {item["id"]: resolve_audio("phrases/" + item["id"], slug) for item in phrases()},
    }


def build_tour(db, category="Tout", rng=None):
    rng = rng or random.Random()
    state = mots_state(db)
    cfg = PALIERS[state["palier"]]
    pool = eligible_words(words_for(db, category), cfg["niveau"])
    fresh = [item for item in pool if item["mot"] != state["last_mot"]] or pool
    word = rng.choice(fresh)
    letters = list(word["mot"])
    return {
        "mot": word["mot"],
        "image": word["image"],
        "theme": word["theme"],
        "palier": state["palier"],
        "show_model": cfg["show_model"],
        "highlight_expected": cfg["highlight_expected"],
        "dictate": cfg["dictate"],
        "letters": letters,
        "positions": build_positions(word["mot"], state["palier"], rng),
        "audio": _audio(word["mot"], letters, active_slug(db)),
        "speech": _speech(word["mot"], letters),
    }


def _attempts(window):
    attempts = []
    for item in window:
        if isinstance(item, dict):
            attempts.append(Attempt(bool(item.get("success")), bool(item.get("help_used"))))
    return attempts


def apply_result(mot, erreurs, aide, duree, category="Tout"):
    """Enregistre le mot terminé et renvoie le tour suivant."""
    mot = str(mot or "").strip().upper()
    try:
        erreurs = max(0, min(100, int(erreurs)))
    except (TypeError, ValueError):
        erreurs = 0
    aide = bool(aide)
    try:
        duree = float(duree)
    except (TypeError, ValueError):
        duree = 0
    duree = max(0, min(duree, 3600))
    known = {item["mot"] for item in eligible_words(words_for(load_db(), "Tout"), 3)}
    promoted = False

    def mutate(db):
        nonlocal promoted
        state = mots_state(db)
        played = state["palier"]
        if mot in known:
            success = word_succeeded(erreurs, aide)
            window = _attempts(state["window"])
            window.append(Attempt(success, aide))
            decision = next_state(played, window, state["locked"])
            state["palier"] = decision.palier
            state["window"] = [
                {"success": item.success, "help_used": item.help_used}
                for item in decision.window
            ]
            state["last_mot"] = mot
            entry = {
                "mot": mot,
                "palier": played,
                "success": success,
                "erreurs": erreurs,
                "aide": aide,
                "duree": duree,
                "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
                "promoted": decision.promoted,
                "demoted": decision.demoted,
            }
            state["recent"] = [entry] + state["recent"]
            state["recent"] = state["recent"][:RECENT_WORDS]
            promoted = decision.promoted
        db["mots"] = state

    update_db(mutate)
    tour = build_tour(load_db(), category)
    return {"ok": True, "promoted": promoted, "tour": tour}
