"""Dévoiler la mise à jour : Manon garde l'ancienne version, puis tout passe d'un coup."""

import json
import os
import re

import pytest

import blueprints.devoilement as pages
from services import devoilement, storage

LANCEUR = b"""@echo off\r\nchcp 65001 >nul\r\ntitle App Manon - Soeur\r\ncd /d "%~dp0"\r\n\r\npython app.py\r\nshutdown /l /f\r\n"""
LANCEUR_MARTIN = b"""@echo off\r\nsetlocal\r\nchcp 65001 >nul\r\ntitle App Manon\r\ncd /d "%~dp0"\r\npython app.py\r\n"""

DONNEES = {
    "photo": [{"id": 1, "path": "static/photos/a.jpg", "title": "a.jpg", "tags": ["Famille"]}],
    "photo_themes": [{"name": "Famille", "img": "f.png"}],
    "planning_log": {"2026-12-22": ["rout_1"]},
    "games_config": {"bubble": {"best_score": 10, "show_aim_hints": True}},
    "mots": {"palier": "1a", "window": []},
}


def _ecrire(path, contenu):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(contenu, dict):
        contenu = json.dumps(contenu).encode()
    path.write_bytes(contenu)


def _lire(path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """Le PC de Manon : l'ancien dossier plein, le nouveau vide à côté."""
    ancien, nouveau = tmp_path / "App-Manon", tmp_path / "App-Manon-Noël"
    nouveau.mkdir()
    _ecrire(ancien / "app.py", b"# ancienne version\n")
    _ecrire(ancien / "database.json", DONNEES)
    _ecrire(ancien / "Lancer-Manon-Soeur.bat", LANCEUR)
    _ecrire(ancien / "Lancer-Manon-Martin.bat", LANCEUR_MARTIN)
    _ecrire(ancien / "static/photos/a.jpg", b"photo")
    _ecrire(ancien / "static/music/chanson.mp3", b"musique")
    _ecrire(ancien / "static/css/style.css", b"ancien style")
    _ecrire(ancien / "logs/clicks/2026-12-22.jsonl", b'{"a": 1}\n')
    base = nouveau / "database.json"
    monkeypatch.setattr(devoilement, "BASE_DIR", str(nouveau))
    monkeypatch.setattr(devoilement, "database_path", lambda: str(base))
    monkeypatch.setattr(storage, "database_path", lambda: str(base))
    monkeypatch.setattr(devoilement, "_copie", {"en_cours": False, "faits": 0, "total": 0, "erreur": ""})
    devoilement.initialiser()
    return ancien, nouveau


@pytest.fixture
def prepare(pc):
    devoilement.preparer(str(pc[0])).join(10)
    assert devoilement.copie_en_cours()["erreur"] == ""
    assert devoilement.phase() == "preparation"
    return pc


def _contenu(dossier):
    return {str(p.relative_to(dossier)): p.read_bytes() for p in dossier.rglob("*") if p.is_file()}


def _client():
    from app import app
    return app.test_client()


def test_un_dossier_neuf_commence_cache_et_un_pc_normal_ne_change_pas(pc, tmp_path, monkeypatch):
    assert devoilement.phase() == "a_preparer"
    assert devoilement.port() == 5001
    assert devoilement.candidats() == [str(pc[0])]
    assert _client().get("/").headers["Location"].endswith("/admin/devoiler")

    monkeypatch.setattr(devoilement, "BASE_DIR", str(tmp_path / "pc-martin"))
    monkeypatch.setattr(devoilement, "database_path", lambda: str(pc[0] / "database.json"))
    devoilement.initialiser()
    assert devoilement.phase() == "normale"
    assert devoilement.port() == 5000


def test_preparer_copie_tout_sans_toucher_a_l_ancien_dossier(pc):
    ancien, nouveau = pc
    avant = _contenu(ancien)
    devoilement.preparer(str(ancien)).join(10)
    assert _contenu(ancien) == avant
    assert _lire(nouveau / "database.json") == DONNEES
    assert (nouveau / "static/photos/a.jpg").read_bytes() == b"photo"
    assert (nouveau / "static/music/chanson.mp3").read_bytes() == b"musique"
    assert (nouveau / "logs/clicks/2026-12-22.jsonl").exists()
    assert not (nouveau / "static/css/style.css").exists()
    # Une photo modifiée ici ne doit pas changer celle que Manon voit.
    assert not os.path.samefile(ancien / "static/photos/a.jpg", nouveau / "static/photos/a.jpg")


@pytest.mark.parametrize("dossier", ["", "relatif", "/nulle/part"])
def test_mauvais_dossier_refuse(pc, dossier):
    with pytest.raises(ValueError):
        devoilement.preparer(dossier)
    with pytest.raises(ValueError):
        devoilement.preparer(str(pc[1]))
    assert devoilement.phase() == "a_preparer"


def test_les_essais_de_martin_ne_comptent_pas_mais_l_admin_enregistre(prepare, monkeypatch):
    import app as module

    def interdit(*_args):
        raise AssertionError("un essai de Martin a été enregistré")

    monkeypatch.setattr(module, "atomic_write_json", interdit)
    avant = _lire(prepare[1] / "database.json")
    client = _client()
    assert client.post("/api/games/ballons/best", json={"score": 99}).status_code == 200
    assert client.post("/planning/validate", json={"unique_id": "rout_9"}).status_code == 200
    assert client.post("/writing/api/resultat/Tout", json={"mot": "CHAT", "erreurs": 0}).status_code == 200
    assert client.post("/compter/api/resultat", json={"n": 1, "kind": "donne", "premier": True}).status_code == 200
    assert client.post("/api/log", json={"events": [{"type": "click"}]}).status_code == 200
    assert client.post("/api/courrier/abc/vu").status_code == 200
    client.get("/games/ballons/index.html")
    client.get("/jeux/bulles")
    assert _lire(prepare[1] / "database.json") == avant

    client.post("/admin/puzzle/save", data={"level": "5", "mode": "swap"})
    assert _lire(prepare[1] / "database.json")["puzzle_config"]["level"] == 5
    assert "en préparation" in client.get("/admin").data.decode("utf-8")


def test_chaque_route_qui_enregistre_est_classee(monkeypatch):
    """Une nouvelle route de jeu oubliée ferait compter les essais de Martin."""
    from app import app
    admin = {"delete_tag", "api_create_writing_theme", "api_add_media", "api_update_file_tags",
             "api_bulk_update_file_tags", "api_bulk_add_inbox", "api_delete_media", "api_create_theme",
             "api_add_story_complex", "api_update_theme", "api_delete_theme", "api_delete_story",
             "api_add_word", "api_delete_word", "api_create_tag", "personnes.api_photo_personnes"}
    sans_ecriture = {"api_check_word"}
    inconnues, noms = [], set()
    for regle in app.url_map.iter_rules():
        noms.add(regle.endpoint)
        if "POST" not in regle.methods or regle.rule.startswith("/admin"):
            continue
        if regle.endpoint not in pages.ROUTES_DE_MANON | admin | sans_ecriture:
            inconnues.append((regle.endpoint, regle.rule))
    assert inconnues == []
    assert pages.ROUTES_DE_MANON | admin | sans_ecriture <= noms


def test_devoiler_change_seulement_le_debut_des_lanceurs(prepare):
    ancien, nouveau = prepare
    client = _client()
    client.post("/admin/devoiler/maintenant")          # case non cochée
    assert devoilement.phase() == "preparation"
    client.post("/admin/devoiler/maintenant", data={"sur": "on"})
    assert devoilement.phase() == "devoile"
    assert devoilement.port() == 5000

    for nom, original, relais in (("Lancer-Manon-Soeur.bat", LANCEUR, "noel.bat"),
                                  ("Lancer-Manon-Martin.bat", LANCEUR_MARTIN, "noel-martin.bat")):
        change = (ancien / nom).read_bytes()
        # Même taille et même suite : un lanceur déjà ouvert finit normalement.
        assert len(change) == len(original)
        suite = original.index(b"cd /d")
        assert change[suite:] == original[suite:]
        assert change[:suite].decode().rstrip() == '@call "%~dp0{}"&&exit /b'.format(relais)
        texte = (ancien / relais).read_text(encoding="utf-8")
        assert 'call "{}"'.format(nouveau / nom) in texte

    client.post("/admin/devoiler/annuler")
    assert devoilement.phase() == "preparation"
    assert (ancien / "Lancer-Manon-Soeur.bat").read_bytes() == LANCEUR
    assert (ancien / "Lancer-Manon-Martin.bat").read_bytes() == LANCEUR_MARTIN
    assert not list(ancien.glob("noel*"))


def test_un_lanceur_bloque_ne_laisse_rien_a_moitie(prepare, monkeypatch):
    ancien, _nouveau = prepare
    vrai, appels = devoilement._ecrire_debut, []

    def ecrire(chemin, octets):
        appels.append(chemin)
        if len(appels) == 2:
            raise PermissionError(13, "Accès refusé")
        vrai(chemin, octets)

    monkeypatch.setattr(devoilement, "_ecrire_debut", ecrire)
    with pytest.raises(ValueError):
        devoilement.devoiler()
    assert devoilement.phase() == "preparation"
    assert (ancien / "Lancer-Manon-Soeur.bat").read_bytes() == LANCEUR
    assert not list(ancien.glob("noel*"))


def test_apres_le_bouton_les_deux_histoires_se_rejoignent(prepare):
    ancien, nouveau = prepare
    # Martin prépare : une photo, un proche, un nouveau thème.
    ici = _lire(nouveau / "database.json")
    ici["photo"].append({"id": 2, "path": "static/photos/famille-1.jpg", "tags": ["Reçues"],
                         "envoi": {"id": "x", "de": "Mamie"}})
    ici["photo"][0]["personnes"] = ["Mamie"]
    ici["courrier"] = {"proches": [{"pid": "p", "nom": "Mamie"}]}
    ici["photo_themes"].append({"name": "Reçues", "img": "r.jpg"})
    _ecrire(nouveau / "database.json", ici)
    _ecrire(nouveau / "static/photos/famille-1.jpg", b"de Mamie")
    # Manon joue pendant ce temps, et quelqu'un ajoute une photo dans l'ancienne version.
    la_bas = _lire(ancien / "database.json")
    la_bas["planning_log"]["2026-12-24"] = ["rout_1", {"id": "rout_2", "option": ["Pain"]}]
    la_bas["games_config"]["bubble"]["best_score"] = 25
    la_bas["mots"] = {"palier": "1b", "window": [{"success": True}]}
    la_bas["photo"].append({"id": 2, "path": "static/photos/b.jpg", "tags": ["Famille"]})
    _ecrire(ancien / "database.json", la_bas)
    _ecrire(ancien / "static/photos/b.jpg", b"autre")
    _ecrire(ancien / "logs/clicks/2026-12-22.jsonl", b'{"a": 1}\n{"a": 2}\n')

    assert devoilement.reprendre() is False            # rien avant le bouton
    devoilement.devoiler()
    assert devoilement.reprendre() is True
    fini = _lire(nouveau / "database.json")
    assert fini["planning_log"] == la_bas["planning_log"]
    assert fini["games_config"]["bubble"]["best_score"] == 25
    assert fini["mots"]["palier"] == "1b"
    assert fini["courrier"] == ici["courrier"]
    assert fini["photo"][0]["personnes"] == ["Mamie"]
    assert [(p["id"], p["path"]) for p in fini["photo"]] == [
        (1, "static/photos/a.jpg"), (2, "static/photos/famille-1.jpg"), (3, "static/photos/b.jpg")]
    assert [t["name"] for t in fini["photo_themes"]] == ["Famille", "Reçues"]
    assert (nouveau / "static/photos/b.jpg").read_bytes() == b"autre"
    assert (nouveau / "static/photos/famille-1.jpg").read_bytes() == b"de Mamie"
    assert (nouveau / "logs/clicks/2026-12-22.jsonl").read_text() == '{"a": 1}\n{"a": 2}\n'

    # Aux lancements suivants, plus rien à reprendre.
    assert devoilement.reprendre() is False
    assert _lire(nouveau / "database.json") == fini


def test_un_souci_a_la_reprise_n_empeche_pas_d_ouvrir(prepare):
    ancien, nouveau = prepare
    devoilement.devoiler()
    (ancien / "database.json").write_text("{cassé", encoding="utf-8")
    assert devoilement.reprendre() is False
    assert "repris" in devoilement.lire_etat()["erreur"]
    assert _lire(nouveau / "database.json") == DONNEES


def test_fusion_garde_les_suppressions_et_les_reglages_de_martin():
    base = {"photo": [{"id": 1, "path": "a"}, {"id": 2, "path": "b"}], "memory_config": {"num_pairs": 6}}
    ancien = {"photo": [{"id": 1, "path": "a"}, {"id": 2, "path": "b"}], "memory_config": {"num_pairs": 4}}
    nouveau = {"photo": [{"id": 1, "path": "a"}], "memory_config": {"num_pairs": 8}}
    assert devoilement.fusionner(base, ancien, nouveau) == nouveau


def test_les_lanceurs_connaissent_la_preparation():
    racine = os.path.join(os.path.dirname(__file__), "..")
    for nom in ("Lancer-Manon-Soeur.bat", "Lancer-Manon-Martin.bat"):
        with open(os.path.join(racine, nom), encoding="ascii") as handle:
            texte = handle.read()
        assert "devoilement\\en-preparation" in texte
    assert re.search(r'set "PORT=5001"', texte)
