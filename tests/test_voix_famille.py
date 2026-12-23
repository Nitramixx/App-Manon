"""La voix des proches : qui sait dire quoi, et où l'app la joue."""

import io
import json
import random
import wave

from services import voix_famille


def _wav(seconds=0.2):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buffer.getvalue()


def test_le_catalogue_prefere_la_voix_enregistree(tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path))
    _prete("Mamie", "prenom")
    from blueprints import voix as voix_module
    from services.personnes import voix_id

    db = {"photo": [{"personnes": ["Mamie"]}]}
    original_resolve = voix_module.resolve_audio
    original_load = voix_module.load_db
    voix_module.resolve_audio = lambda item_id, slug: "/synthese.wav" if item_id == voix_id("Mamie") else None
    voix_module.load_db = lambda: db
    try:
        from flask import Flask
        app = Flask(__name__)
        app.register_blueprint(voix_module.voix_bp)
        body = app.test_client().get("/api/voix").get_json()
    finally:
        voix_module.resolve_audio = original_resolve
        voix_module.load_db = original_load
    assert body["prenoms"]["Mamie"]["url"] == "/static/audio/personnes/mamie/prenom.wav"
    assert voix_module.phrases_catalogue(db)["bravo"]["text"] == "Bravo Manon !"


def _prete(prenom, *phrases):
    """La personne a enregistré ces phrases, sans passer par ffmpeg."""
    dossier, _slug = voix_famille._dossier(prenom)
    voix_famille.os.makedirs(dossier, exist_ok=True)
    items = voix_famille._items(prenom)
    for phrase in phrases:
        items[phrase] = voix_famille._ecrire_wav(dossier, {"id": phrase, "text": phrase}, _wav(), "test", 0)
    voix_famille._ecrire_manifest(prenom, items)


def test_les_phrases_correspondent_a_ce_que_dit_l_app():
    from services.catalog import phrases
    from services.compter import compter_phrases
    ids = [ligne_id for ligne_id, _texte in voix_famille.LIGNES]
    assert len(ids) == len(set(ids)) == 60 and ids[0] == "prenom"
    compter = dict(compter_phrases())
    # Tout ce que Compter peut dire est dans la série, sauf « bravo », qui est dans l'essentiel.
    assert voix_famille.LIGNES_COMPTER - {"qui_a_faim"} == set(compter) - {"bravo"}
    textes = dict(voix_famille.LIGNES)
    assert all(textes[cle] == texte for cle, texte in compter.items())
    catalogue = {item["id"] for item in phrases()}
    joues_seulement_par_un_proche = {"prenom", "bonjour", "merci", "aie", "ouille", "youpi", "waouh", "trouve"}
    assert set(ids) - voix_famille.LIGNES_COMPTER - joues_seulement_par_un_proche <= catalogue


def test_api_voix_donne_les_voix_des_proches(tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path / "audio"))
    base = tmp_path / "database.json"
    base.write_text(json.dumps({"photo": [{"id": 1, "personnes": ["Tonton Jean"]}]}), encoding="utf-8")
    monkeypatch.setattr("services.storage.database_path", lambda: str(base))
    _prete("Mamie", "prenom", "bonjour", "merci")
    _prete("tonton jean", "merci", "qui_a_faim")
    from app import app
    famille = app.test_client().get("/api/voix").get_json()["famille"]
    assert sorted(famille) == ["accueil_bienvenue", "lieu_compter_faim", "merci"]
    assert sorted(v["prenom"] for v in famille["merci"]) == ["Mamie", "Tonton Jean"]   # écrit comme sur les photos
    assert famille["accueil_bienvenue"][0]["url"].startswith("/static/audio/personnes/mamie/bonjour.wav")


def test_compter_ne_melange_jamais_deux_voix(tmp_path, monkeypatch):
    from services.compter import plan_session
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path))
    _prete("Mamie", *(voix_famille.LIGNES_COMPTER - {"n-4"}))
    assert voix_famille.voix_pour_compter() == {}                  # il en manque une
    _prete("Papa", *voix_famille.LIGNES_COMPTER)
    voix = voix_famille.voix_pour_compter()
    assert voix_famille.voix_pour_compter("papa") == voix
    assert voix_famille.voix_pour_compter("Mamie") == {}           # sa photo, mais pas une autre voix
    for essai in plan_session({"knower": 3}, "princesse", "", random.Random(1), voix)["trials"]:
        lignes = dict(essai["lines"])
        assert lignes.pop("bravo")["url"] is None                  # pas enregistré : voix habituelle
        for clip in lignes.pop("counts") + lignes.pop("ya") + list(lignes.values()):
            assert "/papa/" in clip["url"]


def test_une_fiche_par_personne(tmp_path, monkeypatch):
    """Lien, photos et voix se rejoignent, même écrits autrement ; une voix sans lien reste là."""
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path / "audio"))
    monkeypatch.setenv("FAMILLE_URL", "https://photos.example")
    base = tmp_path / "database.json"
    base.write_text(json.dumps({
        "photo": [{"id": 1, "path": "static/photos/a.jpg", "personnes": ["mamie", "Manon"]}],
        "courrier": {"proches": [{"pid": "abc123", "nom": "Mamie", "jeton": "secret"}]},
    }), encoding="utf-8")
    monkeypatch.setattr("services.storage.database_path", lambda: str(base))
    _prete("Mamie", "prenom", "bonjour", "n-1")
    _prete("Papa", "merci")
    from app import app
    page = app.test_client().get("/admin/personnes").data.decode("utf-8")
    assert page.count("<h2>Mamie</h2>") == 1 and "<h3>Mamie</h3>" not in page
    assert "https://photos.example/p/secret" in page and "/static/photos/a.jpg" in page
    assert "<strong>2/7</strong>" in page and "<strong>1/43</strong>" in page
    assert "<h3>Papa</h3>" in page and "/audio/personnes/papa/merci.wav" in page
    assert 'name="nom" value="Papa"' in page and 'value="Manon"' not in page     # c'est elle qui reçoit
