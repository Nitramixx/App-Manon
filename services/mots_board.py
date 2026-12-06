"""Construit les tuiles d'un mot pour un palier. Le hasard est injecté."""

import random

from config_ia import ALPHABET, PALIERS


def pick_intruders(forbidden, count, rng):
    pool = [letter for letter in ALPHABET if letter not in forbidden]
    rng.shuffle(pool)
    return pool[: max(0, count)]


def build_positions(mot, palier_id, rng=None):
    rng = rng or random.Random()
    cfg = PALIERS[palier_id]
    letters = list(mot)
    forbidden = set(letters)
    if cfg["mode"] == "word_letters":
        unique = []
        for letter in letters:
            if letter not in unique:
                unique.append(letter)
        extras = pick_intruders(set(unique), cfg.get("intruders", 0), rng)
        tiles = unique + extras
        rng.shuffle(tiles)
        return [{"expected": letter, "tiles": list(tiles)} for letter in letters]

    positions = []
    for letter in letters:
        if "choices" in cfg:
            count = cfg["choices"]
        else:
            count = rng.randint(cfg["choices_min"], cfg["choices_max"])
        extras = pick_intruders(forbidden, count - 1, rng)
        tiles = [letter] + extras
        rng.shuffle(tiles)
        positions.append({"expected": letter, "tiles": tiles})
    return positions
