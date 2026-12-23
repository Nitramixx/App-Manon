"""Les photos des proches : du faux Cloudflare jusqu'à l'album, et le cœur en retour."""

import hashlib
import io
import json
import threading
import urllib.error

import pytest
from PIL import Image

from services import courrier, storage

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

    def envoyer(self, envoi_id, data, pid=PID, type_="image/jpeg", date=1000):
        self.photos[envoi_id] = {"id": envoi_id, "pid": pid, "type": type_,
                                 "taille": len(data), "date": date, "data": data}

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
    monkeypatch.setattr(courrier, "_etat", {"dernier": None, "erreur": ""})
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
    assert courrier.relever() == (True, "1 nouvelle(s) photo(s).")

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
    photo_id = courrier.recues(storage.load_db())[0]["id"]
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
    assert lettre["visage"] == "/static/photos/a.jpg"
    premiere = courrier.non_vues(storage.load_db())[0]
    assert premiere["envoi"]["date"] == 1000 and lettre["id"] == premiere["id"]
    page = client.get(lettre["url"]).data.decode("utf-8")
    assert 'id="courrier-coeur"' in page and "courrier-suite" in page
    for photo in courrier.recues(storage.load_db()):
        client.post("/api/courrier/{}/vu".format(photo["id"]))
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
    page = client.get("/admin/courrier").data.decode("utf-8")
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
    assert client.post("/admin/courrier/photo/7/retirer").status_code == 404   # pas une photo reçue
    assert client.post("/admin/courrier/photo/{}/retirer".format(photo["id"])).status_code == 302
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
