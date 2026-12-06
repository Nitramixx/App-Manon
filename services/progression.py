"""Adaptation de palier. Fonction pure : aucun fichier, aucun hasard."""

from config_ia import (
    PALIER_ORDER,
    PROGRESS_DEMOTE_MAX,
    PROGRESS_HELP_STREAK,
    PROGRESS_PROMOTE_MIN,
    PROGRESS_WINDOW,
)


class Attempt:
    def __init__(self, success, help_used):
        self.success = bool(success)
        self.help_used = bool(help_used)


class Decision:
    def __init__(self, palier, window, changed, promoted, demoted):
        self.palier = palier
        self.window = tuple(window)
        self.changed = bool(changed)
        self.promoted = bool(promoted)
        self.demoted = bool(demoted)


def word_succeeded(errors, help_used):
    """Un mot est réussi avec au plus une erreur et sans aide automatique."""
    try:
        count = int(errors)
    except (TypeError, ValueError):
        return False
    return count <= 1 and not help_used


def next_state(palier, window, locked):
    """Décide du palier après un mot terminé.

    `window` contient déjà la tentative qui vient de finir.
    On ne change jamais de palier au milieu d'un mot : l'appelant
    n'appelle cette fonction qu'une fois le mot terminé.
    Après un changement, la fenêtre renvoyée est vide.
    """
    if palier not in PALIER_ORDER:
        palier = PALIER_ORDER[0]
    attempts = tuple(window)[-PROGRESS_WINDOW:]
    if locked:
        return Decision(palier, attempts, False, False, False)

    index = PALIER_ORDER.index(palier)
    successes = sum(1 for item in attempts if item.success)
    help_streak = (
        len(attempts) >= PROGRESS_HELP_STREAK
        and all(item.help_used for item in attempts[-PROGRESS_HELP_STREAK:])
    )
    full = len(attempts) >= PROGRESS_WINDOW
    demote = index > 0 and (help_streak or (full and successes <= PROGRESS_DEMOTE_MAX))
    promote = (
        not demote
        and full
        and successes >= PROGRESS_PROMOTE_MIN
        and index < len(PALIER_ORDER) - 1
    )
    if demote:
        return Decision(PALIER_ORDER[index - 1], (), True, False, True)
    if promote:
        return Decision(PALIER_ORDER[index + 1], (), True, True, False)
    return Decision(palier, attempts, False, False, False)
