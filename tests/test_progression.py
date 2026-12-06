import random

from services.catalog import eligible_words, has_accent
from services.mots_board import build_positions
from services.progression import Attempt, next_state, word_succeeded


def attempts(pattern):
    """pattern uses R (réussi), H (aide), E (erreur sans aide)."""
    made = []
    for mark in pattern:
        if mark == "R":
            made.append(Attempt(True, False))
        elif mark == "H":
            made.append(Attempt(False, True))
        else:
            made.append(Attempt(False, False))
    return made


def test_success_needs_at_most_one_error_and_no_help():
    assert word_succeeded(0, False) is True
    assert word_succeeded(1, False) is True
    assert word_succeeded(2, False) is False
    assert word_succeeded(0, True) is False
    assert word_succeeded(1, True) is False
    assert word_succeeded("x", False) is False


def test_promote_after_eight_successes_and_reset_window():
    decision = next_state("1a", attempts("R" * 10), locked=False)
    assert decision.promoted is True
    assert decision.demoted is False
    assert decision.changed is True
    assert decision.palier == "1b"
    assert decision.window == ()


def test_seven_successes_stay_on_the_same_step():
    decision = next_state("2a", attempts("R" * 7 + "E" * 3), locked=False)
    assert decision.changed is False
    assert decision.palier == "2a"
    assert len(decision.window) == 10


def test_four_successes_step_down():
    decision = next_state("1b", attempts("R" * 4 + "E" * 6), locked=False)
    assert decision.demoted is True
    assert decision.promoted is False
    assert decision.palier == "1a"
    assert decision.window == ()


def test_five_successes_do_not_step_down():
    decision = next_state("2b", attempts("R" * 5 + "E" * 5), locked=False)
    assert decision.changed is False
    assert decision.palier == "2b"


def test_three_helped_words_step_down_before_ten_words():
    decision = next_state("2c", attempts("H" * 3), locked=False)
    assert decision.demoted is True
    assert decision.palier == "2b"
    assert decision.window == ()


def test_help_streak_steps_down_even_when_the_ratio_would_not():
    decision = next_state("3a", attempts("R" * 7 + "H" * 3), locked=False)
    assert decision.demoted is True
    assert decision.promoted is False
    assert decision.palier == "2c"
    assert decision.window == ()


def test_two_helped_words_do_not_step_down():
    decision = next_state("2a", attempts("R" * 8 + "H" * 2), locked=False)
    assert decision.promoted is True
    assert decision.palier == "2b"


def test_locked_palier_never_moves():
    up = next_state("1a", attempts("R" * 10), locked=True)
    down = next_state("2a", attempts("H" * 3), locked=True)
    assert up.changed is False and up.palier == "1a" and len(up.window) == 10
    assert down.changed is False and down.palier == "2a" and len(down.window) == 3


def test_edges_do_not_move_past_the_ends():
    top = next_state("3a", attempts("R" * 10), locked=False)
    bottom = next_state("1a", attempts("H" * 3), locked=False)
    assert top.changed is False and top.palier == "3a"
    assert bottom.changed is False and bottom.palier == "1a"


def test_window_resets_so_the_next_word_starts_clean():
    decision = next_state("1a", attempts("R" * 10), locked=False)
    assert decision.window == ()
    follow = next_state(decision.palier, attempts("E"), locked=False)
    assert follow.changed is False
    assert follow.palier == "1b"
    assert len(follow.window) == 1


def test_sliding_window_ignores_attempts_older_than_ten():
    decision = next_state("1b", attempts("E" + "R" * 10), locked=False)
    assert decision.promoted is True
    assert decision.palier == "2a"
    assert decision.window == ()


def test_accented_words_wait_for_level_three():
    words = [
        {"mot": "CHAT", "image": "🐱", "theme": "animaux"},
        {"mot": "FÊTE", "image": "🎉", "theme": "fete"},
    ]
    assert has_accent("FÊTE") is True
    assert has_accent("CHAT") is False
    easy = [item["mot"] for item in eligible_words(words, 1)]
    hard = [item["mot"] for item in eligible_words(words, 3)]
    assert easy == ["CHAT"]
    assert hard == ["CHAT", "FÊTE"]


def test_tiles_follow_the_palier_rules():
    rng = random.Random(1)
    copy = build_positions("MAMAN", "1a", rng)
    assert sorted(copy[0]["tiles"]) == ["A", "M", "N"]
    assert all(sorted(item["tiles"]) == ["A", "M", "N"] for item in copy)
    # Même en 1a, les tuiles ne restent pas dans l'ordre du mot.
    assert copy[0]["tiles"] != ["M", "A", "N"]

    mixed = build_positions("CHAT", "1b", random.Random(2))
    assert len(mixed[0]["tiles"]) == 6
    assert set("CHAT").issubset(mixed[0]["tiles"])

    heard = build_positions("BUS", "2a", random.Random(3))
    assert all(len(item["tiles"]) == 2 and item["expected"] in item["tiles"] for item in heard)

    four = build_positions("LIT", "2c", random.Random(4))
    assert all(len(item["tiles"]) == 4 for item in four)

    free = build_positions("PAIN", "3a", random.Random(5))
    assert all(4 <= len(item["tiles"]) <= 6 and item["expected"] in item["tiles"] for item in free)
