"""Catalogue versionné des mots, des lettres et des phrases."""

import json
import re
import unicodedata

from config_ia import data_path


def _read(name):
    with open(data_path(name), "r", encoding="utf-8") as handle:
        return json.load(handle)


def shipped_words():
    data = _read("mots.json")
    return data if isinstance(data, list) else []


def active_words(db):
    if isinstance(db, dict) and isinstance(db.get("mots_words"), list):
        return db["mots_words"]
    return shipped_words()


def letter_pronunciations():
    data = _read("lettres_prononciation.json")
    return data if isinstance(data, dict) else {}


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
