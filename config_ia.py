"""Réglages de l'aide vocale, du journal et de l'exercice Mots.

Les seuils et les identifiants vivent ici pour pouvoir être changés
sans ouvrir la logique des exercices.
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LOG_RETENTION_DAYS = 180
LOG_MAX_EVENTS = 200
LOG_MAX_BYTES = 64 * 1024
LOG_TARGET_MAX_LEN = 120

PALIER_ORDER = ("1a", "1b", "2a", "2b", "2c", "3a")
PROGRESS_WINDOW = 10
PROGRESS_PROMOTE_MIN = 8
PROGRESS_DEMOTE_MAX = 4
PROGRESS_HELP_STREAK = 3
RECENT_WORDS = 20

DEFAULT_VOICE_SLUG = "defaut"
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# dictate : none (mot visible), letter (lettre à l'oreille), word (mot entier).
# mode word_letters : les tuiles sont les lettres du mot.
# mode choice : un petit choix pour la lettre en cours.
PALIERS = {
    "1a": {
        "niveau": 1,
        "show_model": True,
        "highlight_expected": True,
        "dictate": "none",
        "mode": "word_letters",
        "intruders": 0,
    },
    "1b": {
        "niveau": 1,
        "show_model": True,
        "highlight_expected": False,
        "dictate": "none",
        "mode": "word_letters",
        "intruders": 2,
    },
    "2a": {
        "niveau": 2,
        "show_model": True,
        "highlight_expected": False,
        "dictate": "letter",
        "mode": "choice",
        "choices": 2,
    },
    "2b": {
        "niveau": 2,
        "show_model": True,
        "highlight_expected": False,
        "dictate": "letter",
        "mode": "choice",
        "choices": 3,
    },
    "2c": {
        "niveau": 2,
        "show_model": False,
        "highlight_expected": False,
        "dictate": "letter",
        "mode": "choice",
        "choices": 4,
    },
    "3a": {
        "niveau": 3,
        "show_model": False,
        "highlight_expected": False,
        "dictate": "word",
        "mode": "choice",
        "choices_min": 4,
        "choices_max": 6,
    },
}


def logs_clicks_dir():
    override = os.environ.get("MANON_LOGS_DIR")
    if override:
        return override
    return os.path.join(BASE_DIR, "logs", "clicks")


def database_path():
    override = os.environ.get("MANON_DATABASE")
    if override:
        return override
    return os.path.join(BASE_DIR, "database.json")


def data_path(name):
    return os.path.join(BASE_DIR, "data", name)
