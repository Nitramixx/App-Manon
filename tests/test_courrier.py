"""Le courrier des proches : du faux Cloudflare jusqu'à Manon, et le cœur en retour."""

import hashlib
import io
import json
import subprocess
import threading
import urllib.error
import wave

import pytest
from PIL import Image

from services import conversion, courrier, storage, voix_famille

PID = "abc123def456"


def _id(n):
    return "{}-{:016x}".format(7203000000000 - n, n)


def _jpeg(taille=(400, 200), couleur=(200, 30, 30), exif=None):
    flux = io.BytesIO()
    options = {"exif": exif} if exif else {}
    Image.new("RGB", taille, couleur).save(flux, "JPEG", **options)
    return flux.getvalue()


class FauxCloudflare:
    """Les quatre adresses /pc/ de cloudflare/photos-famille/src/app.js."""

    def __init__(self):
        self.photos, self.etats, self.proches, self.panne = {}, {}, None, None

    def envoyer(self, envoi_id, data, pid=PID, type_="image/jpeg", date=1000, **plus):
        self.photos[envoi_id] = {"id": envoi_id, "pid": pid, "type": type_,
                                 "taille": len(data), "date": date, "data": data, **plus}

    def __call__(self, methode, chemin, donnees=None, timeout=30):
        if self.panne:
            raise self.panne
        if chemin == "/pc/proches":
            self.proches = donnees
            reponse = {"ok": True}
        elif chemin == "/pc/etats":
            for ligne in donnees:
                self.etats.setdefault(ligne["id"], {}).update(ligne)
                if ligne.get("recu") or ligne.get("illisible") or ligne.get("retire"):
                    self.photos.pop(ligne["id"], None)
            reponse = {"ok": True}
        elif chemin == "/pc/attente":
            reponse = {"envois": [{k: v for k, v in p.items() if k != "data"} for p in self.photos.values()]}
        else:
            return io.BytesIO(self.photos[chemin.split("/")[-1]]["data"])
        return io.BytesIO(json.dumps(reponse).encode())


@pytest.fixture
def cloud(tmp_path, monkeypatch):
    base = tmp_path / "database.json"
    base.write_text(json.dumps({
        "photo": [{"id": 7, "path": "static/photos/a.jpg", "title": "a.jpg", "tags": ["Famille"],
                   "personnes": ["Mamie"]}],
        "courrier": {"proches": [{"pid": PID, "nom": "Mamie", "jeton": "j" * 32}]},
    }), encoding="utf-8")
    monkeypatch.setattr("services.storage.database_path", lambda: str(base))
    monkeypatch.setattr(courrier, "BASE_DIR", str(tmp_path))
    monkeypatch.setenv("MANON_PERSONNES_AUDIO", str(tmp_path / "audio"))
    monkeypatch.setenv("FAMILLE_URL", "https://photos.example")
    monkeypatch.setenv("FAMILLE_CLE", "k" * 40)
    monkeypatch.setattr(courrier, "_etat", {"dernier": None, "erreur": "", "erreur_video": "", "videos": 0})
    monkeypatch.setattr(courrier, "_videos_en_pause", {})
    faux = FauxCloudflare()
    monkeypatch.setattr(courrier, "_appel", faux)
    return faux


def _client():
    from app import app
    return app.test_client()


def test_une_photo_arrive_dans_l_album(cloud, tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # téléphone tenu droit : l'image est couchée dans le fichier
    cloud.envoyer(_id(1), _jpeg(exif=exif))
    assert courrier.relever() == (True, "1 nouveauté.")

    db = storage.load_db()
    photo = db["photo"][0]
    assert photo["id"] == 8 and photo["tags"] == ["Reçues"]
    assert photo["envoi"]["de"] == "Mamie"
    assert "personnes" not in photo          # l'expéditeur n'est pas sur la photo
    with Image.open(tmp_path / "static" / "photos" / photo["title"]) as image:
        assert image.size == (200, 400) and image.format == "JPEG"
        assert not image.getexif()
    assert db["photo_themes"] == [{"name": "Reçues", "img": "famille-recues.jpg"}]
    assert (tmp_path / "static" / "uploads" / "themes" / "famille-recues.jpg").exists()
    assert cloud.etats[_id(1)]["recu"] is True
    assert db["courrier"]["sortie"] == {}


def test_accuse_perdu_pas_de_doublon(cloud):
    cloud.envoyer(_id(1), _jpeg())
    courrier.relever()
    cloud.envoyer(_id(1), _jpeg())           # Cloudflare n'a pas retenu « arrivée »
    courrier.relever()
    assert len(courrier.recues(storage.load_db())) == 1


def test_deux_photos_du_meme_nom_et_grande_taille(cloud, tmp_path):
    cloud.envoyer(_id(1), _jpeg((4000, 3000)))
    cloud.envoyer(_id(2), _jpeg((300, 300)))
    courrier.relever()
    titres = {p["title"] for p in courrier.recues(storage.load_db())}
    assert len(titres) == 2
    tailles = sorted(Image.open(tmp_path / "static" / "photos" / t).size for t in titres)
    assert tailles == [(300, 300), (2560, 1920)]


def test_photo_iphone_heic(cloud):
    pillow_heif = pytest.importorskip("pillow_heif")
    flux = io.BytesIO()
    pillow_heif.from_pillow(Image.new("RGB", (320, 240), "blue")).save(flux, format="HEIF")
    cloud.envoyer(_id(1), flux.getvalue(), type_="image/heic")
    assert courrier.relever()[0]
    assert len(courrier.recues(storage.load_db())) == 1


def test_fichier_illisible_ne_bloque_pas_les_autres(cloud):
    cloud.envoyer(_id(1), b"pas une photo")
    cloud.envoyer(_id(2), _jpeg())
    courrier.relever()
    assert len(courrier.recues(storage.load_db())) == 1
    assert cloud.etats[_id(1)]["illisible"] is True


def test_heic_sans_module_reste_en_attente(cloud, monkeypatch):
    monkeypatch.setattr(courrier, "HEIC_OK", False)
    cloud.envoyer(_id(1), b"faux heic", type_="image/heic")
    ok, message = courrier.relever()
    assert not ok and "pillow-heif" in message
    assert _id(1) in cloud.photos and _id(1) not in cloud.etats


def test_lien_coupe_la_photo_n_arrive_pas(cloud):
    cloud.envoyer(_id(1), _jpeg(), pid="fff000fff000")
    courrier.relever()
    assert courrier.recues(storage.load_db()) == []
    assert cloud.etats[_id(1)]["retire"] is True


def test_panne_puis_retour_du_reseau(cloud):
    cloud.envoyer(_id(1), _jpeg())
    courrier.relever()
    photo_id = courrier.recues(storage.load_db())[0]["envoi"]["id"]
    cloud.panne = urllib.error.URLError("hors ligne")
    client = _client()
    assert client.post("/api/courrier/{}/vu".format(photo_id)).status_code == 200
    assert client.post("/api/courrier/{}/coeur".format(photo_id)).status_code == 200
    assert courrier.relever()[0] is False
    cloud.panne = None
    assert courrier.relever()[0] is True
    assert cloud.etats[_id(1)]["vu"] and cloud.etats[_id(1)]["coeur"]


def test_lettres_dans_l_ordre_et_bulle(cloud):
    cloud.envoyer(_id(2), _jpeg(), date=2000)
    cloud.envoyer(_id(1), _jpeg(), date=1000)
    courrier.relever()
    client = _client()
    lettre = client.get("/api/courrier").get_json()["lettre"]
    assert lettre["voix"]["text"] == "Mamie t'a envoyé une photo !"
    assert lettre["genre"] == "photo"
    assert lettre["visage"] == "/static/photos/a.jpg"
    premiere = courrier.non_vues(storage.load_db())[0]
    assert premiere["envoi"]["date"] == 1000 and lettre["id"] == premiere["envoi"]["id"]
    page = client.get(lettre["url"]).data.decode("utf-8")
    assert 'id="courrier-coeur"' in page and "courrier-suite" in page
    assert 'href="/famille"' in page                                  # retour vers les visages
    # Ouverte une fois : la bulle annonce la suivante, jamais la même.
    seconde = client.get("/api/courrier").get_json()["lettre"]
    assert seconde["id"] != lettre["id"]
    assert "courrier-suite" not in client.get(seconde["url"]).data.decode("utf-8")
    assert "courrier-suite" not in client.get(lettre["url"]).data.decode("utf-8")
    assert client.get("/api/courrier").get_json()["lettre"] is None


def test_liens_des_proches(cloud):
    client = _client()
    client.post("/admin/courrier/proche", data={"nom": "tonton jean"})
    client.post("/admin/courrier/proche", data={"nom": "MAMIE"})        # déjà là
    noms = [p["nom"] for p in courrier.proches(storage.load_db())]
    assert noms == ["Mamie", "Tonton Jean"]
    courrier.relever()
    jeton = courrier.proches(storage.load_db())[1]["jeton"]
    assert cloud.proches[1]["empreinte"] == hashlib.sha256(jeton.encode()).hexdigest()
    assert jeton not in json.dumps(cloud.proches)                        # le jeton reste sur le PC
    page = client.get("/admin/personnes").data.decode("utf-8")
    assert "https://photos.example/p/" + jeton in page

    client.post("/admin/courrier/proche/{}/lien".format(PID))
    assert courrier.proches(storage.load_db())[0]["jeton"] != "j" * 32
    client.post("/admin/courrier/proche/{}/retirer".format(PID))
    courrier.relever()
    assert [p["nom"] for p in cloud.proches] == ["Tonton Jean"]


def test_retirer_une_photo(cloud, tmp_path):
    cloud.envoyer(_id(1), _jpeg())
    courrier.relever()
    photo = courrier.recues(storage.load_db())[0]
    client = _client()
    assert client.post("/admin/courrier/envoi/7/retirer").status_code == 404   # pas une photo reçue
    assert client.post("/admin/courrier/envoi/{}/retirer".format(photo["envoi"]["id"])).status_code == 302
    courrier.relever()
    assert not (tmp_path / "static" / "photos" / photo["title"]).exists()
    assert cloud.etats[_id(1)]["retire"] is True
    assert [p["id"] for p in storage.load_db()["photo"]] == [7]


def test_reglages_absents(monkeypatch):
    monkeypatch.delenv("FAMILLE_CLE", raising=False)
    monkeypatch.setenv("FAMILLE_URL", "http://photos.example")      # la clé ne part jamais en clair
    assert courrier.config()[2] == ["FAMILLE_URL", "FAMILLE_CLE"]
    assert courrier.relever()[0] is False


def test_l_admin_n_efface_pas_une_photo_qui_arrive(cloud):
    """load_data puis save_data dans une route : l'écriture du courrier attend son tour."""
    dedans, suite = threading.Event(), threading.Event()

    @storage.exclusif
    def route():
        db = storage.load_db()
        dedans.set()
        suite.wait(5)
        storage.atomic_write_json(storage.database_path(), db)

    admin = threading.Thread(target=route)
    admin.start()
    dedans.wait(5)
    cloud.envoyer(_id(1), _jpeg())
    releve = threading.Thread(target=courrier.relever)
    releve.start()
    releve.join(0.5)
    suite.set()
    admin.join(5)
    releve.join(5)
    assert len(courrier.recues(storage.load_db())) == 1


def test_toutes_les_sauvegardes_de_app_sont_protegees():
    import ast
    source = open("app.py", encoding="utf-8").read()
    for noeud in ast.parse(source).body:
        if isinstance(noeud, ast.FunctionDef) and noeud.decorator_list:
            if "save_data(" in ast.get_source_segment(source, noeud):
                assert "exclusif" in [ast.unparse(d) for d in noeud.decorator_list], noeud.name


# ---------- Vidéos et vocaux ----------

avec_ffmpeg = pytest.mark.skipif(not voix_famille.ffmpeg_exe(), reason="ffmpeg absent")


def _media(tmp_path, nom, *arguments):
    """Un vrai fichier fabriqué par ffmpeg, comme un téléphone l'enverrait."""
    chemin = tmp_path / nom
    subprocess.run([voix_famille.ffmpeg_exe(), "-y", "-loglevel", "error", *arguments, str(chemin)], check=True)
    return chemin.read_bytes()


def _son(tmp_path, nom="vocal.webm", duree=2):
    return _media(tmp_path, nom, "-f", "lavfi", "-i", "sine=440:duration={}".format(duree))


def _film(tmp_path, nom, taille, *codec):
    return _media(tmp_path, nom, "-f", "lavfi", "-i", "testsrc=size={}:rate=10:duration=1".format(taille),
                  "-f", "lavfi", "-i", "sine=440:duration=1", *codec)


def _relever_tout():
    resultat = courrier.relever()
    for fil in threading.enumerate():
        if fil.name == "courrier-videos":
            fil.join(60)
    courrier.relever()
    return resultat


@avec_ffmpeg
def test_un_vocal_arrive_s_ecoute_et_se_reecoute(cloud, tmp_path):
    cloud.envoyer(_id(1), _son(tmp_path), type_="audio/webm", genre="vocal")
    assert courrier.relever() == (True, "1 nouveauté.")
    db = storage.load_db()
    vocal = db["courrier"]["vocaux"][0]
    assert 1.8 < vocal["duree"] < 2.3
    assert (tmp_path / vocal["path"]).stat().st_size > 1000
    assert len(db["photo"]) == 1                                  # rien dans les albums

    client = _client()
    lettre = client.get("/api/courrier").get_json()["lettre"]
    assert lettre["genre"] == "vocal" and lettre["voix"]["text"] == "Mamie t'a envoyé un message !"
    assert client.get("/api/famille").get_json()[0]["message"] is None      # pas encore écouté
    page = client.get(lettre["url"]).data.decode("utf-8")
    assert "courrier-vocal" in page and "/" + vocal["path"] in page
    client.post("/api/courrier/{}/coeur".format(_id(1)))
    assert client.get("/api/famille").get_json()[0]["message"]["url"] == "/" + vocal["path"]
    courrier.relever()
    assert cloud.etats[_id(1)]["coeur"] is True
    assert client.post("/admin/courrier/envoi/{}/retirer".format(_id(1))).status_code == 302
    assert not (tmp_path / vocal["path"]).exists()
    assert storage.load_db()["courrier"]["vocaux"] == []


@avec_ffmpeg
def test_une_video_arrive_dans_l_album(cloud, tmp_path):
    cloud.envoyer(_id(1), _film(tmp_path, "a.mov", "2560x1440", "-c:v", "libx264", "-pix_fmt", "yuv420p"),
                  type_="video/quicktime", genre="video")
    cloud.envoyer(_id(2), b"pas une video", type_="video/mp4", genre="video")
    _relever_tout()
    db = storage.load_db()
    assert len(db["video"]) == 1 and db["video"][0]["tags"] == ["Reçues"]
    assert "1920x1080" in conversion._decrire(str(tmp_path / db["video"][0]["path"]))
    assert (tmp_path / "static" / "uploads" / "themes" / "famille-videos.jpg").exists()
    assert cloud.etats[_id(1)]["recu"] is True and cloud.etats[_id(2)]["illisible"] is True
    client = _client()
    lettre = client.get("/api/courrier").get_json()["lettre"]
    assert lettre["voix"]["text"] == "Mamie t'a envoyé une vidéo !"
    assert "<video" in client.get(lettre["url"]).data.decode("utf-8")
    from app import get_themes_for_category
    assert get_themes_for_category(db, "video") == [{"name": "Reçues", "img": "famille-videos.jpg"}]
    assert client.get("/admin/courrier").status_code == 200


@avec_ffmpeg
def test_video_deja_lisible_seulement_recopiee(tmp_path, monkeypatch):
    source = tmp_path / "b.mp4"
    source.write_bytes(_film(tmp_path, "a.mp4", "640x360", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                             "-metadata", "location=+48.85+002.35/"))
    appels, vrai = [], conversion._ffmpeg
    monkeypatch.setattr(conversion, "_ffmpeg", lambda a, t: appels.append(a) or vrai(a, t))
    conversion.video(str(source), str(tmp_path / "c.tmp"))
    assert len(appels) == 2 and "copy" in appels[1]
    assert "location" not in vrai(["-i", str(tmp_path / "c.tmp")], 30).stderr


def test_sans_ffmpeg_tout_attend(cloud, monkeypatch):
    monkeypatch.setattr(conversion, "ffmpeg_exe", lambda: "")
    monkeypatch.setattr(voix_famille, "ffmpeg_exe", lambda: "")
    cloud.envoyer(_id(1), b"x" * 50, type_="audio/mp4", genre="vocal")
    cloud.envoyer(_id(2), b"x" * 50, type_="audio/mp4", genre="vocal", ligne="coucou")
    cloud.envoyer(_id(3), b"x" * 50, type_="video/mp4", genre="video")
    ok, message = _relever_tout()
    assert not ok and message.count("ffmpeg") == 1
    assert "ffmpeg" in courrier.etat()["erreur_video"]
    assert len(cloud.photos) == 3 and cloud.etats == {}
    assert courrier._videos_en_pause                              # pas de nouvel essai à chaque minute


@avec_ffmpeg
def test_une_phrase_pretee_ne_touche_pas_aux_autres(cloud, tmp_path):
    flux = io.BytesIO()
    with wave.open(flux, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x10" * 4000)
    # Un manifeste d'avant, rangé par l'ancien import d'un dossier WhatsApp.
    dossier = tmp_path / "audio" / "mamie"
    dossier.mkdir(parents=True)
    for nom in ("prenom", "bonjour"):
        (dossier / (nom + ".wav")).write_bytes(flux.getvalue())
    (dossier / "manifest.json").write_text(json.dumps({
        "prenom": "Mamie", "slug": "mamie", "erreurs": [{"fichier": "x.ogg", "ligne": "l", "message": "m"}],
        "en_trop": ["y.ogg"], "items": {nom: {"text": nom, "file": nom + ".wav", "source": "a.ogg", "mtime": 1}
                                        for nom in ("prenom", "bonjour")}}), encoding="utf-8")
    page = _client().get("/admin/personnes")
    assert page.status_code == 200 and "/audio/personnes/mamie/bonjour.wav" in page.data.decode()
    cloud.envoyer(_id(1), _son(tmp_path, "c.m4a", 1), type_="audio/mp4", genre="vocal", ligne="coucou")
    silence = _media(tmp_path, "s.m4a", "-f", "lavfi", "-i", "anullsrc", "-t", "1")
    cloud.envoyer(_id(2), silence, type_="audio/mp4", genre="vocal", ligne="prenom")
    courrier.relever()
    assert [p["id"] for p in voix_famille.prises_de("Mamie")] == ["prenom", "bonjour", "coucou"]
    assert voix_famille.avancement(voix_famille.prises_de("Mamie"))[0]["faites"] == 3
    assert cloud.etats[_id(1)]["recu"] and cloud.etats[_id(2)]["illisible"]
    assert cloud.etats[_id(1)]["ligne"] == "coucou" and cloud.etats[_id(2)]["ligne"] == "prenom"
    assert _client().get("/api/courrier").get_json()["lettre"] is None       # ce n'est pas une lettre


def test_cle_absente_sur_cloudflare(cloud):
    cloud.panne = urllib.error.HTTPError("u", 503, "", {}, None)
    assert "PC_CLE" in courrier.relever()[1]


def test_la_photo_de_profil_remplace_celle_de_l_album(cloud, tmp_path):
    from blueprints.famille import proches as visages

    assert visages(storage.load_db())[0]["photo"] == "/static/photos/a.jpg"
    cloud.envoyer(_id(1), _jpeg(), genre="photo", ligne="visage")
    assert courrier.relever()[0]
    db = storage.load_db()
    premiere = tmp_path / "static/photos" / "visage-{}.jpg".format(_id(1))
    assert premiere.exists() and visages(db)[0]["photo"].endswith(premiere.name)
    assert courrier.recues(db) == [] and len(db["photo"]) == 1       # ni lettre, ni photo d'album
    assert cloud.etats[_id(1)]["recu"] and cloud.etats[_id(1)]["ligne"] == "visage"

    cloud.envoyer(_id(2), _jpeg(), genre="photo", ligne="visage")
    courrier.relever()
    assert not premiere.exists() and visages(storage.load_db())[0]["photo"].endswith(_id(2) + ".jpg")

    client = _client()
    assert "visage-{}.jpg".format(_id(2)) in client.get("/admin/personnes").data.decode()
    client.post("/admin/courrier/proche/{}/visage".format(PID))
    courrier.relever()
    assert visages(storage.load_db())[0]["photo"] == "/static/photos/a.jpg"
    assert cloud.etats[_id(2)]["retire"] and not list((tmp_path / "static/photos").glob("visage-*"))


def test_une_photo_de_profil_suffit_pour_etre_dans_ma_famille(cloud):
    from blueprints.famille import proches as visages

    courrier.ajouter_proche("Léo")
    pid = next(p["pid"] for p in courrier.proches(storage.load_db()) if p["nom"] == "Léo")
    assert [v["nom"] for v in visages(storage.load_db())] == ["Mamie"]
    cloud.envoyer(_id(3), _jpeg(), pid=pid, genre="photo", ligne="visage")
    cloud.envoyer(_id(4), b"rien", genre="photo", ligne="visage")
    courrier.relever()
    assert [v["nom"] for v in visages(storage.load_db())] == ["Léo", "Mamie"]
    assert cloud.etats[_id(4)]["illisible"] and cloud.etats[_id(4)]["ligne"] == "visage"


def test_martin_lit_pendant_la_preparation_sans_rien_gacher(cloud, monkeypatch):
    import blueprints.courrier as pages

    cloud.envoyer(_id(1), _jpeg())
    courrier.relever()
    client = _client()
    monkeypatch.setattr(pages, "en_preparation", lambda: True)
    url = client.get("/api/courrier").get_json()["lettre"]["url"]
    assert client.get(url).status_code == 200
    assert client.get("/api/courrier").get_json()["lettre"] is None    # lue une fois : plus de bulle
    courrier.relever()
    assert "vu" not in cloud.etats[_id(1)]                             # le proche n'est pas trompé
    monkeypatch.setattr(pages, "en_preparation", lambda: False)
    assert client.get("/api/courrier").get_json()["lettre"]["url"] == url   # Manon la découvre
