"""Lecture et écriture atomique de database.json."""

import functools
import json
import os
import tempfile
import threading
import time

from flask import g, has_request_context

from config_ia import database_path

# Réentrant : une route « exclusif » peut appeler update_db.
_lock = threading.RLock()


def exclusif(view):
    """Pour une route qui fait load_data puis save_data : personne n'écrit entre les deux.

    Sans cela, une photo de la famille arrivée au milieu (services/courrier.py)
    serait effacée par la sauvegarde.
    """
    @functools.wraps(view)
    def wrapper(*args, **kwargs):
        with _lock:
            return view(*args, **kwargs)
    return wrapper


def essai():
    """Vrai si la page en cours est un essai de Martin : elle marche, mais rien n'est gardé.

    Posé par blueprints/devoilement.py tant que la nouvelle version est cachée à Manon.
    """
    return has_request_context() and bool(g.get("essai"))


def load_db():
    path = database_path()
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("database.json doit être un objet")
    return data


def _remplacer(tmp, path):
    """Windows refuse le remplacement tant qu'une autre page lit le fichier : on insiste un peu."""
    for _ in range(20):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    os.replace(tmp, path)


def atomic_write_json(path, data):
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".db-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=4)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        _remplacer(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def update_db(mutator):
    with _lock:
        data = load_db()
        mutator(data)
        if essai():
            return data
        atomic_write_json(database_path(), data)
        return data
