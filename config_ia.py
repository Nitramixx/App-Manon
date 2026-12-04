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
LOG_BUFFER_FLUSH_COUNT = 20


def logs_clicks_dir():
    override = os.environ.get("MANON_LOGS_DIR")
    if override:
        return override
    return os.path.join(BASE_DIR, "logs", "clicks")
