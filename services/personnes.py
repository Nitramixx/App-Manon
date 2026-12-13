"""Personnes sur les photos : prénoms saisis dans l'admin des photos.

Chaque photo peut porter `personnes` (liste de prénoms). Chaque prénom
distinct devient un élément de voix « prenom:<Prénom> », généré comme les
autres phrases depuis /admin/voix.
"""

import unicodedata

from services.catalog import word_slug


def _clean(name):
    name = " ".join(str(name or "").split())
    if not name:
        return ""
    return name[:1].upper() + name[1:]


def _key(name):
    decomposed = unicodedata.normalize("NFKD", name or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def parse_prenoms(raw):
    """« mamie, Papa ,  » → ["Mamie", "Papa"] (sans doublon, ordre gardé)."""
    if isinstance(raw, list):
        parts = raw
    else:
        parts = str(raw or "").split(",")
    seen = set()
    names = []
    for part in parts:
        name = _clean(part)[:40]
        if not name or _key(name) in seen:
            continue
        seen.add(_key(name))
        names.append(name)
    return names[:12]


def personnes_de(photo):
    raw = photo.get("personnes") if isinstance(photo, dict) else None
    return parse_prenoms(raw) if raw else []


def prenoms_distincts(db):
    """Tous les prénoms posés sur des photos, une fois chacun, triés."""
    found = {}
    for photo in (db.get("photo") or []) if isinstance(db, dict) else []:
        for name in personnes_de(photo):
            found.setdefault(_key(name), name)
    return sorted(found.values(), key=_key)


def voix_id(prenom):
    return "prenom:" + prenom


def voix_fichier(prenom):
    return "prenoms/{}.wav".format(word_slug(prenom))


def photos_with_person(db, prenom, tag=None):
    """Photos où figure `prenom` (accents et majuscules ignorés), éventuellement
    limitées à un tag. Prête pour un futur « Attrape Mamie ! » dans les Ballons."""
    wanted = _key(_clean(prenom))
    if not wanted:
        return []
    chosen = []
    for photo in (db.get("photo") or []) if isinstance(db, dict) else []:
        if tag and tag not in (photo.get("tags") or []):
            continue
        if any(_key(name) == wanted for name in personnes_de(photo)):
            chosen.append(photo)
    return chosen
