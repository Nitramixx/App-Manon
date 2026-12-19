"""Tests des ajouts de la nuit du 2026-12-13 : puzzle adaptatif, prénoms, rapport."""

from datetime import datetime, timedelta

from services import personnes, puzzle_niveau, rapport


def test_puzzle_monte_apres_trois_finis():
    config = puzzle_niveau.etat({})
    assert config["level"] == 3
    for _ in range(3):
        config = puzzle_niveau.apres_partie(config, "fini")
    assert config["level"] == 4
    assert config["streak"] == 0


def test_puzzle_descend_apres_deux_abandons_et_jamais_sous_trois():
    config = dict(puzzle_niveau.etat({}), level=5)
    config = puzzle_niveau.apres_partie(config, "abandon")
    config = puzzle_niveau.apres_partie(config, "fini")  # remet le compteur d'abandons à zéro
    config = puzzle_niveau.apres_partie(config, "abandon")
    assert config["level"] == 5
    config = puzzle_niveau.apres_partie(config, "abandon")
    assert config["level"] == 4
    low = dict(puzzle_niveau.etat({}), level=3)
    for _ in range(4):
        low = puzzle_niveau.apres_partie(low, "abandon")
    assert low["level"] == 3


def test_puzzle_verrouille_ne_bouge_pas():
    config = dict(puzzle_niveau.etat({}), locked=True)
    for _ in range(6):
        config = puzzle_niveau.apres_partie(config, "fini")
    assert config["level"] == 3


def test_puzzle_partie_sans_fin_compte_comme_abandon_sauf_remelange():
    db = {}
    _, premiere = puzzle_niveau.commencer(db)
    puzzle_niveau.commencer(db, suite=True)
    assert db["puzzle_config"]["abandons"] == 0
    _, troisieme = puzzle_niveau.commencer(db)
    assert db["puzzle_config"]["abandons"] == 1
    assert puzzle_niveau.terminer(db, premiere, "fini")[1] is False
    assert puzzle_niveau.terminer(db, troisieme, "fini")[1] is True
    assert puzzle_niveau.terminer(db, troisieme, "fini")[1] is False


def test_prenoms_nettoyes_et_distincts():
    assert personnes.parse_prenoms(" mamie, Papa ,MAMIE,  ") == ["Mamie", "Papa"]
    assert personnes.parse_prenoms("Jean-Pierre, jean pierre, JEANPIERRE") == ["Jean-Pierre"]
    assert personnes.parse_prenoms("élodie", ["Elodie"]) == ["Elodie"]
    assert personnes.parse_prenoms("anne marie", ["Anne-Marie"]) == ["Anne-Marie"]
    db = {"photo": [
        {"id": 1, "tags": ["Famille"], "personnes": ["Mamie"]},
        {"id": 2, "tags": ["Vacances"], "personnes": ["Papa", "Mamie"]},
        {"id": 3, "tags": ["Famille"]},
    ]}
    assert personnes.prenoms_distincts(db) == ["Mamie", "Papa"]
    assert [p["id"] for p in personnes.photos_with_person(db, "mamie")] == [1, 2]
    assert [p["id"] for p in personnes.photos_with_person(db, "Mamie", tag="Famille")] == [1]
    assert personnes.voix_fichier("Élodie") == "prenoms/elodie.wav"


def _event(t, page, kind="page_view", session="s1", **extra):
    event = {"type": kind, "page": page, "session_id": session, "_t": t}
    event.update(extra)
    return event


def test_rapport_temps_sessions_et_signaux():
    t0 = datetime(2026, 12, 10, 14, 0).astimezone()
    events = [
        _event(t0, "/"),
        _event(t0 + timedelta(seconds=5), "/puzzle/play/1"),
        _event(t0 + timedelta(seconds=65), "/puzzle/play/1", kind="click"),
        _event(t0 + timedelta(seconds=125), "/puzzle/play/1", kind="partie",
               data={"jeu": "puzzle", "resultat": "abandon"}),
        _event(t0 + timedelta(seconds=126), "/"),
        # 20 min plus tard : la session est coupée, ce temps ne compte pas
        _event(t0 + timedelta(minutes=21), "/games/ballons/index.html"),
        _event(t0 + timedelta(minutes=21, seconds=4), "/jeux"),
    ]
    db = {"mots": {"palier": "2c"}, "puzzle_config": {"level": 4},
          "games_config": {"ballons": {"best_score": 12}}}
    chiffres = rapport.calculer(events, db, {"Puzzle": "3 × 3"})
    assert chiffres["minutes"]["Puzzle"] == "2 min"
    assert chiffres["jours"] == 1
    assert chiffres["preferees"][0] == "Puzzle"
    assert chiffres["retours_rapides"] == {"Ballons": 1}
    assert chiffres["parties"] == {"Puzzle": {"abandon": 1}}
    sujet, texte, corps = rapport.rediger(chiffres, t0 - timedelta(days=7), t0)
    assert "Puzzle : 3 × 3 → 4 × 4" in texte
    assert "Ballons (record) : 12" in texte
    assert "<h3>Signaux de blocage</h3>" in corps


def test_rapport_du_tous_les_sept_jours():
    now = datetime(2026, 12, 13, 12, 0).astimezone()
    assert rapport.est_du({}, now)
    recent = {"weekly_report": {"last_sent": (now - timedelta(days=3)).isoformat()}}
    assert not rapport.est_du(recent, now)
    old = {"weekly_report": {"last_sent": (now - timedelta(days=7, minutes=1)).isoformat()}}
    assert rapport.est_du(old, now)


def test_rapport_sans_variables_ne_leve_pas(monkeypatch):
    for name in ("REPORT_SMTP_USER", "REPORT_SMTP_PASSWORD", "REPORT_TO"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(rapport, "_log_line", lambda message: None)
    monkeypatch.setattr(rapport, "construire", lambda: ({}, "s", "t", "h"))
    ok, message = rapport.envoyer_maintenant()
    assert ok is False
    assert "REPORT_SMTP_USER" in message
