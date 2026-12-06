"""Mots de l'activité Écriture, lettres et phrases."""

import json
import re
import unicodedata
from urllib.parse import quote

from config_ia import data_path


def _read(name):
    with open(data_path(name), "r", encoding="utf-8") as handle:
        return json.load(handle)


def shipped_words():
    data = _read("mots.json")
    return data if isinstance(data, list) else []


def _normalize(item):
    mot = str(item.get("mot") or item.get("word") or "").strip().upper()
    if not mot:
        return None
    tags = item.get("tags") if isinstance(item.get("tags"), list) else []
    theme = item.get("theme") or (tags[0] if tags else "")
    image = item.get("image")
    if not image:
        image = "/static/uploads/icones/" + quote(mot) + ".png"
    phrase = str(item.get("phrase") or "").strip() or None
    return {"mot": mot, "image": image, "theme": theme, "tags": tags, "phrase": phrase}


def words_for(db, category="Tout"):
    """Les mots déjà saisis dans Écriture. Le fichier de départ ne sert que s'il n'y en a aucun."""
    writing = db.get("writing_words") if isinstance(db, dict) else None
    if isinstance(writing, list) and writing:
        pool = []
        for item in writing:
            word = _normalize(item)
            if not word:
                continue
            if category and category != "Tout":
                if category not in word["tags"] and category != word["theme"]:
                    continue
            pool.append(word)
        if pool:
            return pool
        if category and category != "Tout":
            return words_for(db, "Tout")
    return [_normalize(item) for item in shipped_words() if _normalize(item)]


def active_words(db, category="Tout"):
    return words_for(db, category)


def _letter_entry(letter, raw):
    if isinstance(raw, dict):
        text = str(raw.get("text") or letter).strip() or letter
        phonemes = raw.get("phonemes") if isinstance(raw.get("phonemes"), list) else None
        # « phrase » : phrase porteuse propre à cette lettre (mode "phrase"), ex. « C'est un té. »
        phrase = str(raw.get("phrase") or "").strip() or None
        return {"letter": letter, "text": text, "phonemes": phonemes, "phrase": phrase}
    text = str(raw or letter).strip() or letter
    return {"letter": letter, "text": text, "phonemes": None, "phrase": None}


def letter_specs():
    """Table éditable : texte TTS + phonèmes IPA optionnels pour Mistral."""
    data = _read("lettres_prononciation.json")
    if not isinstance(data, dict):
        return {}
    return {
        str(letter).upper(): _letter_entry(str(letter).upper(), raw)
        for letter, raw in data.items()
    }


def letter_pronunciations():
    """Compat : lettre → texte à faire lire (navigateur ou TTS)."""
    return {letter: spec["text"] for letter, spec in letter_specs().items()}


def word_phrases():
    """Mot (slug) → phrase dite par la voix, avec les accents. Voir data/mots_phrases.json."""
    data = _read("mots_phrases.json")
    if not isinstance(data, dict):
        return {}
    return {
        str(key): str(value).strip()
        for key, value in data.items()
        if not str(key).startswith("_") and str(value).strip()
    }


def phrases():
    data = _read("phrases.json")
    if not isinstance(data, list):
        return []
    return [item for item in data if isinstance(item, dict) and item.get("id") and item.get("text")]


def has_accent(word):
    text = word or ""
    decomposed = unicodedata.normalize("NFD", text)
    if any(unicodedata.combining(char) for char in decomposed):
        return True
    return any(char in "œæŒÆ" for char in text)


def word_slug(word):
    decomposed = unicodedata.normalize("NFKD", word or "")
    ascii_word = "".join(char for char in decomposed if not unicodedata.combining(char))
    slug = re.sub(r"[^a-z0-9]+", "", ascii_word.lower())
    return slug or "mot"


def eligible_words(words, niveau):
    chosen = []
    for item in words:
        mot = str(item.get("mot", "")).strip().upper()
        if not mot:
            continue
        if has_accent(mot) and int(niveau) < 3:
            continue
        chosen.append({
            "mot": mot,
            "image": item.get("image") or "⭐",
            "theme": item.get("theme") or "",
        })
    if chosen:
        return chosen
    return [{"mot": "CHAT", "image": "🐱", "theme": "animaux"}]
