"""Puzzle : la taille de la grille monte et descend toute seule.

Niveaux 3×3 → 4×4 → 5×5 → 6×6. +1 après 3 puzzles finis d'affilée,
−1 après 2 abandons (sortie avant la fin) sans puzzle fini entre les deux.
Pas de chrono. L'état vit dans database.json, clé puzzle_config.
"""

import uuid

NIVEAUX = (3, 4, 5, 6)
FINIS_POUR_MONTER = 3
ABANDONS_POUR_DESCENDRE = 2


def etat(db):
    """Config puzzle complétée (sans écrire) : level, locked, streak, abandons, en_cours."""
    config = db.get("puzzle_config") if isinstance(db, dict) else None
    config = dict(config) if isinstance(config, dict) else {}
    try:
        level = int(config.get("level") or 3)
    except (TypeError, ValueError):
        level = 3
    config["level"] = min(max(level, NIVEAUX[0]), NIVEAUX[-1])
    config["locked"] = bool(config.get("locked"))
    config["streak"] = int(config.get("streak") or 0)
    config["abandons"] = int(config.get("abandons") or 0)
    config.setdefault("mode", "swap")
    config.setdefault("en_cours", None)
    return config


def apres_partie(config, resultat):
    """Nouvelle config après « fini » ou « abandon ». Fonction pure."""
    config = dict(config)
    level = config["level"]
    if resultat == "fini":
        config["streak"] = config.get("streak", 0) + 1
        config["abandons"] = 0
        if config["streak"] >= FINIS_POUR_MONTER:
            config["streak"] = 0
            if not config.get("locked") and level < NIVEAUX[-1]:
                config["level"] = level + 1
    elif resultat == "abandon":
        config["abandons"] = config.get("abandons", 0) + 1
        config["streak"] = 0
        if config["abandons"] >= ABANDONS_POUR_DESCENDRE:
            config["abandons"] = 0
            if not config.get("locked") and level > NIVEAUX[0]:
                config["level"] = level - 1
    config["difficulty"] = config["level"]
    return config


def commencer(db, suite=False):
    """Début d'un puzzle. Un puzzle précédent resté sans fin compte comme abandon,
    sauf quand on remélange le même (suite=True). Renvoie (config, partie_id)."""
    config = etat(db)
    if config.get("en_cours") and not suite:
        config = apres_partie(config, "abandon")
    partie = uuid.uuid4().hex[:12]
    config["en_cours"] = partie
    config["difficulty"] = config["level"]
    db["puzzle_config"] = config
    return config, partie


def terminer(db, partie, resultat):
    """Fin (« fini ») ou sortie (« abandon ») de la partie `partie`.
    Ignorée si ce n'est pas la partie en cours (déjà comptée)."""
    config = etat(db)
    if not partie or config.get("en_cours") != partie or resultat not in ("fini", "abandon"):
        return config, False
    config = apres_partie(config, resultat)
    config["en_cours"] = None
    db["puzzle_config"] = config
    return config, True
