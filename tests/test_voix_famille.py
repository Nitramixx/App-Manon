"""Les vocaux d'un dossier suivent l'ordre chronologique des phrases."""

import io
import wave

from services import voix_famille
from services.personnes import _key


def _wav(seconds=0.2):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buffer.getvalue()


def test_le_plus_ancien_prend_la_premiere_phrase(tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path))
    monkeypatch.setattr(voix_famille, "ffmpeg_exe", lambda: "")
    audio = _wav()
    resultats = voix_famille.importer("mamie", [
        {"name": "recent.wav", "chemin": "Vocaux/recent.wav", "mtime": 30, "data": audio},
        {"name": "note.txt", "chemin": "Vocaux/note.txt", "mtime": 1, "data": b"bonjour"},
        {"name": "ancien.wav", "chemin": "Vocaux/ancien.wav", "mtime": 10, "data": audio},
        {"name": "milieu.ogg", "chemin": "Vocaux/milieu.ogg", "mtime": 20, "data": b"ogg-pas-un-wav"},
    ], ["Mamie"])
    assert resultats[0]["prenom"] == "Mamie"
    assert resultats[0]["ranges"] == 2
    prises = {item["id"]: item["source"] for item in voix_famille.prises_de("Mamie")}
    assert prises["prenom"] == "ancien.wav"
    assert "bravo" not in prises
    assert prises["bravo_continue"] == "recent.wav"
    erreurs = voix_famille.compte_rendu("Mamie")["erreurs"]
    assert erreurs[0]["fichier"] == "milieu.ogg"
    assert erreurs[0]["ligne"] == "Bravo Manon !"
    assert voix_famille.url_prise("Mamie", "prenom") == "/static/audio/personnes/mamie/prenom.wav"


def test_un_dossier_par_personne(tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path))
    audio = _wav()
    resultats = voix_famille.importer("", [
        {"name": "a.wav", "chemin": "Famille/Papa/a.wav", "mtime": 2, "data": audio},
        {"name": "b.wav", "chemin": "Famille/Mamie/b.wav", "mtime": 1, "data": audio},
    ])
    noms = sorted((item["prenom"] for item in resultats), key=_key)
    assert noms == ["Mamie", "Papa"]
    assert voix_famille.prises_de("Papa")[0]["text"] == "C'est Papa."


def test_le_catalogue_prefere_la_voix_enregistree(tmp_path, monkeypatch):
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path))
    voix_famille.importer("Mamie", [
        {"name": "nom.wav", "chemin": "Mamie/nom.wav", "mtime": 1, "data": _wav()},
    ])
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
