"""Personnes sur les photos : prénoms saisis dans l'admin des photos.

Chaque photo peut porter `personnes` (liste de prénoms). Chaque prénom
distinct devient un élément de voix « prenom:<Prénom> », généré comme les
autres phrases depuis /admin/voix.
"""

import unicodedata

from services.catalog import word_slug


def _clean(name):
    """« JEAN-PIERRE » → « Jean-Pierre ». Les espaces autour d'un tiret disparaissent."""
    raw = " ".join(str(name or "").replace("–", "-").replace("—", "-").split())
    if not raw:
        return ""
    chunks = []
    for chunk in raw.split("-"):
        words = []
        for word in chunk.split(" "):
            word = word.strip()
            if word:
                words.append(word[:1].upper() + word[1:].lower())
        if words:
            chunks.append(" ".join(words))
    return "-".join(chunks)[:40]


def _key(name):
    """Même clé pour les majuscules, les accents, les espaces et les tirets.

    « Jean-Pierre », « jean pierre » et « JEANPIERRE » se rejoignent.
    """
    decomposed = unicodedata.normalize("NFKD", name or "")
    flat = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return "".join(c for c in flat if c.isalnum())


def parse_prenoms(raw, connus=None):
    """« mamie, Papa ,  » → ["Mamie", "Papa"] (sans doublon, ordre gardé).

    Si `connus` contient déjà une graphie pour la même clé, c'est elle qu'on garde.
    """
    canon = {}
    for known in connus or []:
        key = _key(known)
        if key and key not in canon:
            canon[key] = known
    if isinstance(raw, list):
        parts = raw
    else:
        parts = str(raw or "").split(",")
    seen = set()
    names = []
    for part in parts:
        name = _clean(part)
        key = _key(name)
        if not name or not key or key in seen:
            continue
        if key in canon:
            name = canon[key]
        else:
            canon[key] = name
        seen.add(key)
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
