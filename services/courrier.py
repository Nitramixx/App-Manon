"""Le courrier de Manon : les photos envoyées par ses proches depuis leur téléphone.

Les photos attendent sur Cloudflare (cloudflare/photos-famille). Tant que l'app est
ouverte, un thread va les chercher, les convertit en JPEG et les range dans l'album
« Reçues ». Dans l'autre sens, il renvoie « arrivée », « vue » et « cœur ».

Variables d'environnement (.env) :
    FAMILLE_URL   adresse de la page, https://photos-manon.<compte>.workers.dev
    FAMILLE_CLE   la même clé que PC_CLE sur Cloudflare

Dans database.json :
    photo[].envoi       {id, pid, de, date, vu, coeur} sur chaque photo reçue
    courrier.proches    [{pid, nom, jeton}] ; le jeton fait le lien personnel
    courrier.a_publier  True tant que Cloudflare n'a pas la dernière liste des proches
    courrier.sortie     {id: {pid, recu, vu, coeur, retire}} pas encore transmis

L'expéditeur n'est jamais mis dans `personnes`, qui dit qui figure SUR la photo :
sinon la photo du chien envoyée par Mamie deviendrait le visage de Mamie.
"""

import hashlib
import io
import json
import os
import re
import secrets
import shutil
import tempfile
import threading
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlsplit

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from config_ia import BASE_DIR
from services.personnes import _clean, _key
from services.storage import load_db, update_db

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_OK = True
except ImportError:
    HEIC_OK = False

ALBUM = "Reçues"
COUVERTURE = "famille-recues.jpg"
INTERVALLE_SECONDES = 60
COTE_MAX = 2560                    # plus grand que l'écran de Manon, sans être énorme
TAILLE_MAX = 40 * 1024 * 1024      # comme TAILLE_MAX dans app.js
PAR_APPEL = 10                     # comme noterEtats dans app.js

_RE_ID = re.compile(r"^\d{13}-[0-9a-f]{16}$")
_RE_PID = re.compile(r"^[a-z0-9]{6,32}$")
_JPEG_COULEUR = ImageCms.createProfile("sRGB")

_passage = threading.Lock()        # un seul relevé à la fois (thread ou bouton de l'admin)
_reveil = threading.Event()
_demarre = threading.Lock()
_etat = {"dernier": None, "erreur": ""}


class PhotoIllisible(Exception):
    """Le fichier n'est pas une photo qu'on sait ouvrir."""


class _SansRedirection(urllib.request.HTTPRedirectHandler):
    """La clé ne doit jamais suivre une redirection vers un autre site."""

    def redirect_request(self, *args, **kwargs):
        return None


_ouvreur = urllib.request.build_opener(_SansRedirection)


# ---------- Réglages ----------

def config():
    """(url, clé, variables manquantes ou invalides)."""
    url = (os.environ.get("FAMILLE_URL") or "").strip().rstrip("/")
    cle = (os.environ.get("FAMILLE_CLE") or "").strip()
    morceaux = urlsplit(url)
    local = morceaux.scheme == "http" and morceaux.hostname in ("127.0.0.1", "localhost")
    manque = []
    if not morceaux.hostname or not (morceaux.scheme == "https" or local):
        manque.append("FAMILLE_URL")
    if not cle:
        manque.append("FAMILLE_CLE")
    return url, cle, manque


def etat():
    return dict(_etat)


def _photos_dir():
    return os.path.join(BASE_DIR, "static", "photos")


def _themes_dir():
    return os.path.join(BASE_DIR, "static", "uploads", "themes")


def _courrier(db):
    if not isinstance(db.get("courrier"), dict):
        db["courrier"] = {}
    courrier = db["courrier"]
    courrier.setdefault("proches", [])
    courrier.setdefault("sortie", {})
    return courrier


def _noter_sortie(db, envoi_id, pid, **etats):
    ligne = _courrier(db)["sortie"].setdefault(envoi_id, {"pid": pid})
    ligne.update(etats)


# ---------- Les proches et leurs liens ----------

def proches(db):
    courrier = db.get("courrier") if isinstance(db.get("courrier"), dict) else {}
    return [p for p in courrier.get("proches") or [] if isinstance(p, dict) and p.get("pid")]


def lien(proche):
    return "{}/p/{}".format(config()[0], proche["jeton"])


def ajouter_proche(nom, connus=None):
    """Crée le lien d'un proche. `connus` : prénoms déjà écrits sur les photos."""
    propre = _clean(nom)
    if not _key(propre):
        raise ValueError("Écris un prénom.")
    propre = next((c for c in connus or [] if _key(c) == _key(propre)), propre)

    def mutate(db):
        courrier = _courrier(db)
        if any(_key(p.get("nom")) == _key(propre) for p in courrier["proches"]):
            raise ValueError("{} a déjà un lien.".format(propre))
        courrier["proches"].append({
            "pid": secrets.token_hex(6), "nom": propre, "jeton": secrets.token_urlsafe(24)})
        courrier["a_publier"] = True

    update_db(mutate)
    relever_bientot()
    return propre


def nouveau_lien(pid):
    """Remplace le lien : l'ancien cesse de marcher."""
    _changer_proche(pid, lambda liste, proche: proche.update(jeton=secrets.token_urlsafe(24)))


def retirer_proche(pid):
    """Coupe le lien. Les photos déjà reçues restent."""
    _changer_proche(pid, lambda liste, proche: liste.remove(proche))


def _changer_proche(pid, action):
    def mutate(db):
        courrier = _courrier(db)
        proche = next((p for p in courrier["proches"] if p.get("pid") == pid), None)
        if not proche:
            raise ValueError("Ce proche n'existe plus.")
        action(courrier["proches"], proche)
        courrier["a_publier"] = True

    update_db(mutate)
    relever_bientot()


# ---------- Ce que dit la voix ----------

def phrase_lettre(nom):
    return "{} t'a envoyé une photo !".format(nom)


def phrase_coeur(nom):
    return "Un cœur pour {} !".format(nom)


def voix_id(genre, nom):
    return "courrier/{}-{}".format(genre, _key(nom))


def phrases_a_generer(db):
    """[(identifiant, texte)] pour le catalogue de voix (services/tts_mistral.py)."""
    lignes = []
    for proche in proches(db):
        lignes.append((voix_id("lettre", proche["nom"]), phrase_lettre(proche["nom"])))
        lignes.append((voix_id("coeur", proche["nom"]), phrase_coeur(proche["nom"])))
    return lignes


# ---------- Les photos reçues ----------

def recues(db):
    return [p for p in db.get("photo") or [] if isinstance(p, dict) and isinstance(p.get("envoi"), dict)]


def trouver(db, photo_id):
    return next((p for p in recues(db) if p.get("id") == photo_id), None)


def non_vues(db):
    """De la plus ancienne à la plus récente : Manon ouvre son courrier dans l'ordre."""
    lettres = [p for p in recues(db) if not p["envoi"].get("vu")]
    return sorted(lettres, key=lambda p: p["envoi"].get("date") or 0)


def marquer(photo_id, quoi):
    """quoi : « vu » ou « coeur ». Renvoie la photo, ou None."""
    trouvee = {}

    def mutate(db):
        photo = trouver(db, photo_id)
        if not photo:
            return
        trouvee["photo"] = photo
        envoi = photo["envoi"]
        if not envoi.get(quoi):
            envoi[quoi] = True
            _noter_sortie(db, envoi["id"], envoi["pid"], **{quoi: True})

    update_db(mutate)
    relever_bientot()
    return trouvee.get("photo")


def retirer_photo(photo_id):
    """Enlève la photo de l'app, du disque et de Cloudflare."""
    trouvee = {}

    def mutate(db):
        photo = trouver(db, photo_id)
        if not photo:
            return
        trouvee["photo"] = photo
        db["photo"] = [p for p in db["photo"] if p is not photo]
        _noter_sortie(db, photo["envoi"]["id"], photo["envoi"]["pid"], retire=True)

    update_db(mutate)
    photo = trouvee.get("photo")
    if not photo:
        return False
    try:
        os.remove(os.path.join(_photos_dir(), os.path.basename(photo["path"])))
    except OSError:
        pass
    _refaire_couverture(load_db())
    relever_bientot()
    return True


def convertir(source, destination):
    """N'importe quelle photo de téléphone → JPEG droit, en sRGB, à la taille de l'écran."""
    try:
        with Image.open(source) as image:
            profil = image.info.get("icc_profile")
            image = ImageOps.exif_transpose(image)
            image.thumbnail((COTE_MAX, COTE_MAX), Image.LANCZOS)
            if profil and image.mode in ("RGB", "RGBA", "L"):
                try:
                    image = ImageCms.profileToProfile(
                        image, ImageCms.ImageCmsProfile(io.BytesIO(profil)), _JPEG_COULEUR,
                        outputMode="L" if image.mode == "L" else image.mode)
                except ImageCms.PyCMSError:
                    pass  # profil abîmé : les couleurs seront un peu différentes, c'est tout
            if image.mode in ("RGBA", "LA", "P", "PA"):
                image = image.convert("RGBA")
                fond = Image.new("RGB", image.size, "white")
                fond.paste(image, mask=image.getchannel("A"))
                image = fond
            # Rien d'autre que l'image : ni lieu, ni appareil.
            image.convert("RGB").save(destination, "JPEG", quality=88, exif=b"", icc_profile=None)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        if getattr(exc, "errno", None):
            raise  # disque plein, droits… : ce n'est pas la faute de la photo
        raise PhotoIllisible(str(exc)) from exc


def _refaire_couverture(db):
    """L'image de l'album « Reçues » est la dernière photo arrivée."""
    derniere = max(recues(db), key=lambda p: p["envoi"].get("date") or 0, default=None)
    if not derniere:
        return
    try:
        os.makedirs(_themes_dir(), exist_ok=True)
        with Image.open(os.path.join(_photos_dir(), os.path.basename(derniere["path"]))) as image:
            ImageOps.fit(image, (480, 480), centering=(0.5, 0.35)).save(
                os.path.join(_themes_dir(), COUVERTURE), "JPEG", quality=85)
    except OSError as exc:
        _journal("couverture de l'album non faite : {}".format(exc))


def _ranger(envoi, nom, fichier):
    """Ajoute la photo à l'album. Sans effet si elle y est déjà."""
    def mutate(db):
        if any(p["envoi"].get("id") == envoi["id"] for p in recues(db)):
            _noter_sortie(db, envoi["id"], envoi["pid"], recu=True)
            return
        photos = db.setdefault("photo", [])
        # En tête : l'album commence par la plus récente.
        photos.insert(0, {
            "id": max((p.get("id", 0) for p in photos), default=0) + 1,
            "path": "static/photos/" + fichier,
            "tags": [ALBUM],
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "title": fichier,      # les pages Photos s'en servent comme nom de fichier
            "envoi": {"id": envoi["id"], "pid": envoi["pid"], "de": nom,
                      "date": envoi["date"], "vu": False, "coeur": False},
        })
        tags = db.setdefault("available_tags", {}).setdefault("photo", [])
        if ALBUM not in tags:
            tags.append(ALBUM)
            tags.sort()
        themes = db.setdefault("photo_themes", [])
        if not any(t.get("name") == ALBUM for t in themes):
            themes.append({"name": ALBUM, "img": COUVERTURE})
        _noter_sortie(db, envoi["id"], envoi["pid"], recu=True)

    update_db(mutate)


# ---------- Échanges avec Cloudflare ----------

def _appel(methode, chemin, donnees=None, timeout=30):
    url, cle, _manque = config()
    corps = None if donnees is None else json.dumps(donnees).encode("utf-8")
    requete = urllib.request.Request(url + chemin, data=corps, method=methode, headers={
        "Authorization": "Bearer " + cle,
        "Content-Type": "application/json",
        "User-Agent": "App-Manon",
    })
    return _ouvreur.open(requete, timeout=timeout)


def _json(methode, chemin, donnees=None):
    with _appel(methode, chemin, donnees) as reponse:
        return json.load(reponse)


def _publier_proches():
    db = load_db()
    if not (db.get("courrier") or {}).get("a_publier"):
        return
    liste = proches(db)
    _json("PUT", "/pc/proches", [
        {"pid": p["pid"], "nom": p["nom"],
         "empreinte": hashlib.sha256(p["jeton"].encode("ascii")).hexdigest()} for p in liste])

    def mutate(db):
        if proches(db) == liste:       # sinon la liste a changé entre-temps : prochain passage
            _courrier(db)["a_publier"] = False

    update_db(mutate)


def _vider_sortie():
    while True:
        sortie = dict((load_db().get("courrier") or {}).get("sortie") or {})
        lot = dict(list(sortie.items())[:PAR_APPEL])
        if not lot:
            return
        _json("POST", "/pc/etats", [dict(ligne, id=envoi_id) for envoi_id, ligne in lot.items()])

        def mutate(db):
            restant = _courrier(db)["sortie"]
            for envoi_id, ligne in lot.items():
                if restant.get(envoi_id) == ligne:   # un cœur ajouté entre-temps repartira
                    del restant[envoi_id]

        update_db(mutate)


def _telecharger(envoi, dossier):
    chemin = os.path.join(dossier, "photo")
    with _appel("GET", "/pc/envois/{pid}/{id}".format(**envoi), timeout=120) as reponse, \
            open(chemin, "wb") as sortie:
        shutil.copyfileobj(reponse, sortie)
    taille = os.path.getsize(chemin)
    if taille != envoi["taille"]:
        raise OSError("téléchargement incomplet ({} octets sur {})".format(taille, envoi["taille"]))
    return chemin


def _valide(envoi):
    return (isinstance(envoi, dict) and _RE_ID.match(str(envoi.get("id")))
            and _RE_PID.match(str(envoi.get("pid"))) and isinstance(envoi.get("date"), int)
            and isinstance(envoi.get("taille"), int) and 0 < envoi["taille"] <= TAILLE_MAX)


def _prendre(envoi, nom):
    """Télécharge, convertit et range une photo. Renvoie True si elle est dans l'album."""
    fichier = "famille-{}.jpg".format(envoi["id"])
    final = os.path.join(_photos_dir(), fichier)
    os.makedirs(_photos_dir(), exist_ok=True)
    with tempfile.TemporaryDirectory() as dossier:
        brut = _telecharger(envoi, dossier)
        partiel = final + ".tmp"
        try:
            convertir(brut, partiel)
            os.replace(partiel, final)
        except PhotoIllisible as exc:
            if not HEIC_OK and re.search(r"hei[cf]", str(envoi.get("type"))):
                raise RuntimeError("pillow-heif n'est pas installé : photo d'iPhone laissée en attente") from exc
            _journal("photo illisible de {} : {}".format(nom, exc))
            update_db(lambda db: _noter_sortie(db, envoi["id"], envoi["pid"], illisible=True))
            return False
        finally:
            if os.path.exists(partiel):
                os.remove(partiel)
    _ranger(envoi, nom, fichier)
    return True


def relever():
    """Un passage complet. Renvoie (ok, message) et ne lève jamais."""
    _url, _cle, manque = config()
    if manque:
        return False, "Il manque dans .env : " + ", ".join(manque)
    with _passage:
        nouvelles, soucis = 0, []
        try:
            _publier_proches()
            _vider_sortie()
            attente = [e for e in _json("GET", "/pc/attente")["envois"] if _valide(e)]
            noms = {p["pid"]: p["nom"] for p in proches(load_db())}
            for envoi in attente:
                try:
                    # Lien coupé après l'envoi : la photo ne doit plus arriver.
                    if envoi["pid"] not in noms:
                        update_db(lambda db: _noter_sortie(db, envoi["id"], envoi["pid"], retire=True))
                    elif _prendre(envoi, noms[envoi["pid"]]):
                        nouvelles += 1
                except Exception as exc:  # noqa: BLE001 - une photo en échec ne bloque pas les autres
                    soucis.append(str(exc))
            if nouvelles:
                _refaire_couverture(load_db())
            _vider_sortie()
        except Exception as exc:  # noqa: BLE001 - réseau, Cloudflare, disque : on réessaiera
            soucis.append(_expliquer(exc))
        _etat["dernier"] = datetime.now().strftime("%d/%m/%Y à %H:%M")
        souci = " ; ".join(soucis)
        if souci and souci != _etat["erreur"]:
            _journal(souci)      # une seule ligne par panne, pas une par minute
        _etat["erreur"] = souci
    if souci:
        return False, souci
    return True, "{} nouvelle(s) photo(s).".format(nouvelles)


def _expliquer(exc):
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 401:
            return "Cloudflare refuse la clé : FAMILLE_CLE et PC_CLE doivent être identiques."
        return "Cloudflare a répondu {}.".format(exc.code)
    if isinstance(exc, (urllib.error.URLError, TimeoutError)):
        return "Pas de connexion à Cloudflare ({}).".format(getattr(exc, "reason", exc))
    return str(exc) or exc.__class__.__name__


def _journal(message):
    """logs/courrier.log, jamais affiché à Manon."""
    try:
        dossier = os.path.join(BASE_DIR, "logs")
        os.makedirs(dossier, exist_ok=True)
        with open(os.path.join(dossier, "courrier.log"), "a", encoding="utf-8") as handle:
            handle.write("{} {}\n".format(datetime.now().astimezone().isoformat(timespec="seconds"), message))
    except OSError:
        pass


def relever_bientot():
    """Réveille le thread : un cœur part tout de suite, sans faire attendre Manon."""
    _reveil.set()


def relever_en_arriere_plan():
    if not _demarre.acquire(blocking=False):
        return None

    def boucle():
        while True:
            _reveil.clear()
            relever()
            _reveil.wait(INTERVALLE_SECONDES)

    thread = threading.Thread(target=boucle, name="courrier", daemon=True)
    thread.start()
    return thread
