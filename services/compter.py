"""Compter : quelqu'un a faim, Manon lui donne N choses à manger.

Une séance, cinq petits essais :
  regarde  la voix compte en donnant, puis dit le total ;
  repete   Manon donne avec la voix et redit chaque nombre ;
  donne    elle choisit seule combien, puis touche le personnage : « c'est fini » ;
  montre   elle désigne l'assiette de N entre deux ;
  donne    encore, avec un autre nombre.

Les nombres changent d'un « donne » à l'autre : « tout donner » ou « toujours
pareil » ne marche pas. Une erreur n'est jamais un échec : on recompte ensemble
et elle corrige. Mais seul un « donne » juste du premier coup compte comme su.
"""

import os
import random
from datetime import datetime
from urllib.parse import quote

from config_ia import (
    BASE_DIR,
    COMPTER_FENETRE,
    COMPTER_JOURS,
    COMPTER_MAX,
    COMPTER_REUSSITES,
)
from services.audio_catalog import resolve_audio


GENRES = ("regarde", "repete", "donne", "montre")
SENSIBILITES = ("basse", "normale", "haute")
# Qui a faim. « famille » s'ajoute quand une photo montre une seule personne.
THEMES = (
    {"id": "princesse", "label": "PRINCESSE"},
    {"id": "lapin", "label": "LAPIN"},
)
ALIMENTS = {
    "princesse": "/static/img/compter/granule.svg",
    "lapin": "/static/img/compter/pomme.svg",
    "famille": "/static/img/compter/gateau.svg",
}
NUMERALS = {1: "un", 2: "deux", 3: "trois", 4: "quatre", 5: "cinq"}
# Elle peut en donner un de trop : il faut savoir recompter jusque-là.
RESERVE_MAX = COMPTER_MAX + 1


def compter_phrases():
    """Textes courts à générer dans la voix (« compter/ya-1 », etc.)."""
    rows = []
    for number, word in NUMERALS.items():
        rows.append(("n-{}".format(number), word.capitalize() + " !"))
        rows.append(("ya-{}".format(number), "Il y en a {} !".format(word)))
        rows.append(("donne-{}".format(number), "Donne-moi {} !".format(word)))
        rows.append(("cest-{}".format(number), "C'est {} !".format(word)))
        rows.append(("bien-{}".format(number), "C'est bien, il y en a {} !".format(word)))
        rows.append(("veut-{}".format(number), "Moi, j'en veux {} !".format(word)))
        rows.append(("montre-{}".format(number), "Montre-moi {} !".format(word)))
    rows.extend((
        ("n-6", "Six !"),
        ("ya-6", "Il y en a six !"),
        ("regarde", "Regarde !"),
        ("repete", "Répète après moi."),
        ("fini", "C'est fini ? Touche-moi !"),
        ("touche", "Touche une assiette !"),
        ("recompte", "On recompte !"),
        ("bravo", "Bravo Manon !"),
    ))
    return rows


def _clips(slug, voix=None):
    """`voix` : {phrase: url} d'un proche qui a enregistré toute la série."""
    voix = voix or {}
    found = {
        key: {"text": text, "url": voix.get(key) or resolve_audio("compter/" + key, slug)}
        for key, text in compter_phrases()
    }
    # Son pas encore généré : on prend le plus proche dans la même voix,
    # plutôt que la voix du navigateur au milieu d'une phrase.
    if not found["bravo"]["url"]:
        found["bravo"]["url"] = resolve_audio("phrases/bravo", slug)
    for number in NUMERALS:
        bien = found["bien-{}".format(number)]
        if not bien["url"] and found["ya-{}".format(number)]["url"]:
            found["bien-{}".format(number)] = found["ya-{}".format(number)]
    return found


def _bound_knower(value):
    try:
        knower = int(value)
    except (TypeError, ValueError):
        knower = 0
    return max(0, min(COMPTER_MAX, knower))


def target_number(knower):
    """Le nombre en cours d'apprentissage."""
    return min(COMPTER_MAX, _bound_knower(knower) + 1)


def normalize(raw):
    if not isinstance(raw, dict):
        raw = {}
    window = []
    for item in raw.get("window") or []:
        # Les anciennes fenêtres (sans date) ne disent rien de ce qu'elle sait faire seule.
        if isinstance(item, dict) and item.get("jour"):
            window.append({"premier": bool(item.get("premier")), "jour": str(item["jour"])})
    return {
        "knower": _bound_knower(raw.get("knower")),
        "window": window[-COMPTER_FENETRE:],
        "locked": bool(raw.get("locked")),
        "micro": raw.get("micro") is not False,
        "sensibilite": raw.get("sensibilite") if raw.get("sensibilite") in SENSIBILITES else "normale",
        "recent": [dict(item) for item in raw.get("recent") or [] if isinstance(item, dict)][:30],
    }


def compter_state(db):
    raw = db.get("compter") if isinstance(db, dict) else None
    return normalize(raw)


def proches(db):
    """Photos d'une seule personne, hors Manon : [{"id", "prenom", "src"}]."""
    photos = db.get("photo") if isinstance(db, dict) else None
    trouves = []
    for item in photos if isinstance(photos, list) else []:
        if not isinstance(item, dict):
            continue
        prenoms = item.get("personnes") or []
        if len(prenoms) != 1 or str(prenoms[0]).strip().lower() == "manon":
            continue
        path = str(item.get("path") or "").replace("\\", "/")
        if ".." in path or not path.startswith("static/photos/"):
            continue
        if not os.path.isfile(os.path.join(BASE_DIR, *path.split("/"))):
            continue
        trouves.append({
            "id": item.get("id"),
            "prenom": str(prenoms[0]),
            "src": "/" + "/".join(quote(part) for part in path.split("/")),
        })
    return trouves


def _connu(state, rng, sauf=None):
    """Un nombre déjà su (autre que `sauf`), d'abord celui qui vient de poser problème."""
    knower = state["knower"]
    vus = set()
    for item in state["recent"]:
        nombre = item.get("n")
        if item.get("kind") != "donne" or nombre in vus or nombre == sauf:
            continue
        vus.add(nombre)
        if isinstance(nombre, int) and 1 <= nombre <= knower and item.get("premier") is False:
            return nombre
    return rng.choice([n for n in range(1, knower + 1) if n != sauf])


def _autre(number, rng):
    """L'autre assiette de « montre-moi » : une quantité voisine, mais visiblement différente."""
    proches_de = [n for n in range(1, RESERVE_MAX) if 0 < abs(n - number) <= 2]
    return rng.choice(proches_de)


def _trial(kind, number, clips, rng):
    trial = {
        "kind": kind,
        "n": number,
        "pool": min(RESERVE_MAX, number + 2) if kind == "donne" else number,
        "lines": {
            "counts": [clips["n-{}".format(i)] for i in range(1, RESERVE_MAX + 1)],
            "ya": [clips["ya-{}".format(i)] for i in range(1, RESERVE_MAX + 1)],
            "cest": clips["cest-{}".format(number)],
            "bien": clips["bien-{}".format(number)],
            "veut": clips["veut-{}".format(number)],
            "bravo": clips["bravo"],
            "fini": clips["fini"],
            "touche": clips["touche"],
            "recompte": clips["recompte"],
            "intro": clips[{
                "regarde": "regarde",
                "repete": "repete",
                "donne": "donne-{}".format(number),
                "montre": "montre-{}".format(number),
            }[kind]],
        },
    }
    if kind == "montre":
        assiettes = [number, _autre(number, rng)]
        rng.shuffle(assiettes)
        trial["assiettes"] = assiettes
    return trial


def plan_session(state, theme, slug, rng=None, voix=None):
    rng = rng or random.Random()
    state = normalize(state)
    if theme not in ALIMENTS:
        theme = THEMES[0]["id"]
    clips = _clips(slug, voix)
    knower = state["knower"]
    ceiling = knower >= COMPTER_MAX
    target = _connu(state, rng) if ceiling else target_number(knower)
    demandes = [target, _connu(state, rng, sauf=target) if knower >= 1 else target]
    rng.shuffle(demandes)
    plan = [
        ("regarde", target),
        ("repete", target),
        ("donne", demandes[0]),
        ("montre", target),
        ("donne", demandes[1]),
    ]
    return {
        "knower": knower,
        "target": target,
        "ceiling": ceiling,
        "theme": theme,
        "aliment": ALIMENTS[theme],
        "micro": {"actif": state["micro"], "sensibilite": state["sensibilite"]},
        "trials": [_trial(kind, number, clips, rng) for kind, number in plan],
    }


def _entier(value):
    try:
        return max(0, min(99, int(value)))
    except (TypeError, ValueError):
        return 0


def apply_result(state, n, kind, premier, aide=False, repetes=0, attendus=0, now=None):
    """Note un essai. Seul un « donne » sur le nombre en cours fait avancer."""
    state = normalize(state)
    now = now or datetime.now().astimezone()
    number = _entier(n)
    kind = kind if kind in GENRES else ""
    entry = {
        "n": number,
        "kind": kind,
        "premier": bool(premier),
        "aide": bool(aide),
        "ts": now.isoformat(timespec="seconds"),
    }
    if kind == "repete" and _entier(attendus):
        entry["repetes"] = _entier(repetes)
        entry["attendus"] = _entier(attendus)
    state["recent"] = [entry] + state["recent"][:29]

    info = {"mastered": False, "knower": state["knower"]}
    if state["locked"] or state["knower"] >= COMPTER_MAX:
        return state, info
    if kind != "donne" or number != target_number(state["knower"]):
        return state, info
    state["window"] = (state["window"] + [{
        "premier": bool(premier),
        "jour": now.date().isoformat(),
    }])[-COMPTER_FENETRE:]
    justes = [item for item in state["window"] if item["premier"]]
    if len(justes) >= COMPTER_REUSSITES and len({item["jour"] for item in justes}) >= COMPTER_JOURS:
        state["knower"] += 1
        state["window"] = []
        info["mastered"] = True
        info["knower"] = state["knower"]
    return state, info
