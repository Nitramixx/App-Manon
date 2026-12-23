"""Le courrier de Manon : photos, vidéos et vocaux envoyés par ses proches.

Ils attendent sur Cloudflare (cloudflare/photos-famille). Tant que l'app est ouverte,
un thread va les chercher, les convertit et les range : photos et vidéos dans l'album
« Reçues », vocaux dans static/audio/courrier. Dans l'autre sens, il renvoie « arrivé »,
« vu » et « cœur ». Une vidéo peut être longue à convertir : elle a son propre thread.

Variables d'environnement (.env) :
    FAMILLE_URL   adresse de la page, https://photos-manon.<compte>.workers.dev
    FAMILLE_CLE   la même clé que PC_CLE sur Cloudflare

Dans database.json :
    photo[].envoi       {id, pid, de, date, vu, coeur} sur chaque photo reçue
    video[].envoi       pareil, avec genre « video »
    courrier.vocaux     [{path, duree, date, envoi}], avec genre « vocal »
    courrier.proches    [{pid, nom, jeton}] ; le jeton fait le lien personnel
    courrier.visages    {clé du prénom: {nom, path, id, pid}}, la photo de profil choisie par chacun
    courrier.essais     [id] ouverts par Martin pendant la préparation (services/devoilement.py)
    courrier.a_publier  True tant que Cloudflare n'a pas la dernière liste des proches
    courrier.sortie     {id: {pid, recu, vu, coeur, retire, ligne}} pas encore transmis

L'expéditeur n'est jamais mis dans `personnes`, qui dit qui figure SUR la photo :
sinon la photo du chien envoyée par Mamie deviendrait le visage de Mamie.

Un envoi avec `ligne` (« prenom », « bravo »…) n'est pas une lettre : c'est la voix du
proche prêtée à l'app, rangée par services/voix_famille.py. Avec la ligne « visage », c'est
sa photo de profil : celle des bulles, à la place d'une photo prise dans les albums.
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
import time
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlsplit

from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

from config_ia import BASE_DIR
from services import conversion, voix_famille
from services.conversion import FfmpegAbsent, MediaIllisible
from services.personnes import _clean, _key
from services.storage import load_db, update_db

try:
    from pillow_heif import register_heif_opener
    register_heif_opener()
    HEIC_OK = True
except ImportError:
    HEIC_OK = False

ALBUM = "Reçues"
VISAGE = "visage"                  # comme VISAGE dans app.js
COUVERTURE = "famille-recues.jpg"
COUVERTURE_VIDEO = "famille-videos.jpg"
INTERVALLE_SECONDES = 60
COTE_MAX = 2560                    # plus grand que l'écran de Manon, sans être énorme
MO = 1024 * 1024
TAILLES = {"photo": 40 * MO, "vocal": 20 * MO, "video": 500 * MO}   # comme TAILLES dans app.js
NOUVEL_ESSAI_VIDEO = 30 * 60       # secondes : ne pas retélécharger 500 Mo toutes les minutes
PAR_APPEL = 10                     # comme noterEtats dans app.js

_RE_ID = re.compile(r"^\d{13}-[0-9a-f]{16}$")
_RE_PID = re.compile(r"^[a-z0-9]{6,32}$")
_JPEG_COULEUR = ImageCms.createProfile("sRGB")

_passage = threading.Lock()        # un seul relevé à la fois (thread ou bouton de l'admin)
_reveil = threading.Event()
_demarre = threading.Lock()
_etat = {"dernier": None, "erreur": "", "erreur_video": "", "videos": 0}
_atelier = threading.Lock()        # une seule conversion de vidéo à la fois
_videos_en_pause = {}              # {id: heure du prochain essai}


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


def sante():
    """Ce qui empêche le courrier d'arriver, pour l'admin (templates/_courrier_etat.html)."""
    return {"manque": config()[2], "etat": etat(), "heic_ok": HEIC_OK, "ffmpeg_ok": bool(conversion.ffmpeg_exe())}


def _photos_dir():
    return os.path.join(BASE_DIR, "static", "photos")


def _videos_dir():
    return os.path.join(BASE_DIR, "static", "videos")


def _vocaux_dir():
    return os.path.join(BASE_DIR, "static", "audio", "courrier")


def _themes_dir():
    return os.path.join(BASE_DIR, "static", "uploads", "themes")


def _courrier(db):
    if not isinstance(db.get("courrier"), dict):
        db["courrier"] = {}
    courrier = db["courrier"]
    courrier.setdefault("proches", [])
    courrier.setdefault("sortie", {})
    courrier.setdefault("vocaux", [])
    courrier.setdefault("visages", {})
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
    """Coupe le lien. Ce qui est déjà arrivé reste."""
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


# ---------- Les photos de profil ----------

def visages(db):
    """{clé du prénom: {nom, path, id, pid}}"""
    courrier = db.get("courrier") if isinstance(db.get("courrier"), dict) else {}
    return courrier.get("visages") or {}


def _changer_visage(nom, nouveau, **etats):
    """Remplace la photo de profil, ou l'enlève si `nouveau` est vide. Renvoie l'ancienne."""
    ancien = {}

    def mutate(db):
        rangs = _courrier(db)["visages"]
        ancien.update(rangs.pop(_key(nom), None) or {})
        if nouveau:
            rangs[_key(nom)] = nouveau
        concerne = nouveau or ancien
        if concerne:
            _noter_sortie(db, concerne["id"], concerne["pid"], ligne=VISAGE, **etats)

    update_db(mutate)
    if ancien and ancien["path"] != (nouveau or {}).get("path"):
        try:
            os.remove(os.path.join(_photos_dir(), os.path.basename(ancien["path"])))
        except OSError:
            pass
    return ancien


def retirer_visage(nom):
    """Enlève la photo de profil de l'app, du disque et de Cloudflare."""
    if not _changer_visage(nom, None, retire=True):
        raise ValueError("Cette personne n'a pas de photo de profil.")
    relever_bientot()


# ---------- Ce que dit la voix ----------

_OBJETS = {"photo": "une photo", "video": "une vidéo", "vocal": "un message"}


def phrase_lettre(nom, genre="photo"):
    return "{} t'a envoyé {} !".format(nom, _OBJETS[genre])


def phrase_coeur(nom):
    return "Un cœur pour {} !".format(nom)


def voix_id(quoi, nom):
    """quoi : « lettre » (une photo), « video », « vocal » ou « coeur »."""
    return "courrier/{}-{}".format("lettre" if quoi == "photo" else quoi, _key(nom))


def phrases_a_generer(db):
    """[(identifiant, texte)] pour le catalogue de voix (services/tts_mistral.py)."""
    lignes = []
    for proche in proches(db):
        for genre in _OBJETS:
            lignes.append((voix_id(genre, proche["nom"]), phrase_lettre(proche["nom"], genre)))
        lignes.append((voix_id("coeur", proche["nom"]), phrase_coeur(proche["nom"])))
    return lignes


def generer_voix():
    """Fait dire à la voix active les annonces qui manquent, en arrière-plan."""
    threading.Thread(target=_generer_voix, name="courrier-voix", daemon=True).start()


def _generer_voix():
    from config_ia import DEFAULT_VOICE_SLUG
    from services import tts_mistral
    from services.audio_catalog import active_slug, resolve_audio
    try:
        if not tts_mistral.mistral_configured():
            return      # le navigateur lira la phrase
        db = load_db()
        slug = active_slug(db) or DEFAULT_VOICE_SLUG
        for item_id, _texte in phrases_a_generer(db):
            if not resolve_audio(item_id, slug):
                with tts_mistral._gen_lock:
                    tts_mistral.generate_item(slug, item_id, db=db)
    except Exception as exc:  # noqa: BLE001 - réseau, quota : on réessaiera au prochain lancement
        _journal("annonce non générée : {}".format(exc))


# ---------- Ce qui est arrivé ----------

def genre_de(lettre):
    return lettre["envoi"].get("genre", "photo")


def recues(db, *genres):
    """Photos, vidéos et vocaux reçus ; `genres` pour n'en garder que certains."""
    courrier = db.get("courrier") if isinstance(db.get("courrier"), dict) else {}
    tout = (db.get("photo") or []) + (db.get("video") or []) + (courrier.get("vocaux") or [])
    lettres = [p for p in tout if isinstance(p, dict) and isinstance(p.get("envoi"), dict)]
    return [p for p in lettres if not genres or genre_de(p) in genres]


def trouver(db, envoi_id):
    return next((p for p in recues(db) if p["envoi"].get("id") == envoi_id), None)


def dernier_vocal(db, nom):
    """Le dernier message de cette personne, une fois que Manon l'a écouté."""
    vocaux = [v for v in recues(db, "vocal") if v["envoi"].get("vu") and _key(v["envoi"]["de"]) == _key(nom)]
    return max(vocaux, key=lambda v: v["envoi"].get("date") or 0, default=None)


def non_vues(db, avec_essais=False):
    """De la plus ancienne à la plus récente : Manon ouvre son courrier dans l'ordre.

    `avec_essais` : sans celles que Martin a déjà ouvertes en préparant la mise à jour.
    """
    essais = (db.get("courrier") or {}).get("essais") or [] if avec_essais else []
    lettres = [p for p in recues(db) if not p["envoi"].get("vu") and p["envoi"].get("id") not in essais]
    return sorted(lettres, key=lambda p: p["envoi"].get("date") or 0)


def marquer(envoi_id, quoi):
    """quoi : « vu » ou « coeur ». Renvoie la lettre, ou None."""
    trouvee = {}

    def mutate(db):
        lettre = trouver(db, envoi_id)
        if not lettre:
            return
        trouvee["lettre"] = lettre
        envoi = lettre["envoi"]
        if not envoi.get(quoi):
            envoi[quoi] = True
            _noter_sortie(db, envoi["id"], envoi["pid"], **{quoi: True})

    update_db(mutate)
    relever_bientot()
    return trouvee.get("lettre")


def noter_essai(envoi_id):
    """Martin a ouvert cette lettre en préparant : ni « vu » pour Manon, ni pour le proche."""
    trouvee = {}

    def mutate(db):
        trouvee["lettre"] = trouver(db, envoi_id)
        essais = _courrier(db).setdefault("essais", [])
        if trouvee["lettre"] and envoi_id not in essais:
            essais.append(envoi_id)

    update_db(mutate)
    return trouvee["lettre"]


def retirer_lettre(envoi_id):
    """Enlève la photo, la vidéo ou le vocal de l'app, du disque et de Cloudflare."""
    trouvee = {}

    def mutate(db):
        lettre = trouver(db, envoi_id)
        if not lettre:
            return
        trouvee["lettre"] = lettre
        for parent, cle in ((db, "photo"), (db, "video"), (_courrier(db), "vocaux")):
            if parent.get(cle):
                parent[cle] = [p for p in parent[cle] if p is not lettre]
        _noter_sortie(db, envoi_id, lettre["envoi"]["pid"], retire=True)

    update_db(mutate)
    lettre = trouvee.get("lettre")
    if not lettre:
        return False
    genre = genre_de(lettre)
    dossier = {"photo": _photos_dir, "video": _videos_dir, "vocal": _vocaux_dir}[genre]()
    try:
        os.remove(os.path.join(dossier, os.path.basename(lettre["path"])))
    except OSError:
        pass
    if genre != "vocal":
        _refaire_couverture(load_db(), genre)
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
        raise MediaIllisible(str(exc)) from exc


def _refaire_couverture(db, genre="photo"):
    """L'image de l'album « Reçues » vient de la dernière photo (ou vidéo) arrivée."""
    derniere = max(recues(db, genre), key=lambda p: p["envoi"].get("date") or 0, default=None)
    if not derniere:
        return
    nom = os.path.basename(derniere["path"])
    try:
        os.makedirs(_themes_dir(), exist_ok=True)
        with tempfile.TemporaryDirectory() as dossier:
            source = os.path.join(_photos_dir(), nom)
            cible = COUVERTURE
            if genre == "video":
                source, cible = os.path.join(dossier, "image.jpg"), COUVERTURE_VIDEO
                conversion.image_de(os.path.join(_videos_dir(), nom), source)
            with Image.open(source) as image:
                ImageOps.fit(image.convert("RGB"), (480, 480), centering=(0.5, 0.35)).save(
                    os.path.join(_themes_dir(), cible), "JPEG", quality=85)
    except (OSError, MediaIllisible, FfmpegAbsent) as exc:
        _journal("couverture de l'album non faite : {}".format(exc))


def _ranger(envoi, nom, fichier, **plus):
    """Ajoute l'envoi à l'album, ou aux vocaux. Sans effet s'il y est déjà."""
    genre = envoi["genre"]

    def mutate(db):
        _noter_sortie(db, envoi["id"], envoi["pid"], recu=True)
        if trouver(db, envoi["id"]):
            return
        fiche = {"id": envoi["id"], "pid": envoi["pid"], "de": nom, "date": envoi["date"],
                 "genre": genre, "vu": False, "coeur": False}
        date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if genre == "vocal":
            _courrier(db)["vocaux"].insert(0, dict(
                plus, path="static/audio/courrier/" + fichier, date=date, envoi=fiche))
            return
        album = db.setdefault(genre, [])
        # En tête : l'album commence par l'envoi le plus récent.
        album.insert(0, {
            "id": max((p.get("id", 0) for p in album), default=0) + 1,
            "path": "static/{}s/{}".format(genre, fichier),
            "tags": [ALBUM],
            "date": date,
            "title": fichier,      # les pages Photos et Vidéos s'en servent comme nom de fichier
            "envoi": fiche,
        })
        tags = db.setdefault("available_tags", {}).setdefault(genre, [])
        if ALBUM not in tags:
            tags.append(ALBUM)
            tags.sort()
        themes = db.setdefault(genre + "_themes", [])
        if not any(t.get("name") == ALBUM for t in themes):
            themes.append({"name": ALBUM, "img": COUVERTURE_VIDEO if genre == "video" else COUVERTURE})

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
    chemin = os.path.join(dossier, "envoi")
    # Le fichier reçu, puis le fichier converti, sans remplir le disque de Manon.
    if shutil.disk_usage(dossier).free < 2 * envoi["taille"] + 500 * MO:
        raise OSError("le disque est presque plein : envoi laissé en attente")
    with _appel("GET", "/pc/envois/{pid}/{id}".format(**envoi), timeout=120) as reponse, \
            open(chemin, "wb") as sortie:
        shutil.copyfileobj(reponse, sortie, MO)
    taille = os.path.getsize(chemin)
    if taille != envoi["taille"]:
        raise OSError("téléchargement incomplet ({} octets sur {})".format(taille, envoi["taille"]))
    return chemin


def _valide(envoi):
    if not isinstance(envoi, dict):
        return False
    envoi.setdefault("genre", "photo")
    return bool(_RE_ID.match(str(envoi.get("id"))) and _RE_PID.match(str(envoi.get("pid")))
                and isinstance(envoi.get("date"), int) and envoi["genre"] in TAILLES
                and isinstance(envoi.get("taille"), int) and 0 < envoi["taille"] <= TAILLES[envoi["genre"]])


def _preparer(convertisseur, brut, dossier, fichier):
    """Convertit à côté puis met en place : jamais de fichier à moitié écrit dans l'app."""
    os.makedirs(dossier, exist_ok=True)
    final = os.path.join(dossier, fichier)
    partiel = final + ".tmp"
    try:
        resultat = convertisseur(brut, partiel)
        os.replace(partiel, final)
        return resultat
    finally:
        if os.path.exists(partiel):
            os.remove(partiel)


def _prendre(envoi, nom):
    """Télécharge, convertit et range un envoi. Renvoie True s'il est chez Manon."""
    genre, base = envoi["genre"], "famille-" + envoi["id"]
    with tempfile.TemporaryDirectory() as dossier:
        brut = _telecharger(envoi, dossier)
        try:
            if envoi.get("ligne") == VISAGE:
                fichier = "visage-" + envoi["id"] + ".jpg"
                _preparer(convertir, brut, _photos_dir(), fichier)
                _changer_visage(nom, {"nom": nom, "path": "static/photos/" + fichier,
                                      "id": envoi["id"], "pid": envoi["pid"]}, recu=True)
            elif envoi.get("ligne"):
                with open(brut, "rb") as fichier:
                    voix_famille.enregistrer_prise(nom, envoi["ligne"], fichier.read())
                update_db(lambda db: _noter_sortie(db, envoi["id"], envoi["pid"], recu=True, ligne=envoi["ligne"]))
            elif genre == "vocal":
                duree = _preparer(conversion.vocal, brut, _vocaux_dir(), base + ".m4a")
                _ranger(envoi, nom, base + ".m4a", duree=duree)
            elif genre == "video":
                _preparer(conversion.video, brut, _videos_dir(), base + ".mp4")
                _ranger(envoi, nom, base + ".mp4")
            else:
                _preparer(convertir, brut, _photos_dir(), base + ".jpg")
                _ranger(envoi, nom, base + ".jpg")
        except (MediaIllisible, voix_famille.PriseInutilisable) as exc:
            if not HEIC_OK and re.search(r"hei[cf]", str(envoi.get("type"))):
                raise RuntimeError("pillow-heif n'est pas installé : photo d'iPhone laissée en attente") from exc
            _journal("{} illisible de {} : {}".format(genre, nom, exc))
            update_db(lambda db: _noter_sortie(
                db, envoi["id"], envoi["pid"], illisible=True, ligne=envoi.get("ligne")))
            return False
    return True


def _lancer_videos(videos, noms):
    """Convertit les vidéos à part : pendant ce temps, photos, vocaux et cœurs circulent."""
    maintenant = time.monotonic()
    pretes = [v for v in videos if _videos_en_pause.get(v["id"], 0) <= maintenant]
    if not pretes or not _atelier.acquire(blocking=False):
        return
    _etat["videos"] = len(pretes)

    def travailler():
        souci = ""
        try:
            for envoi in pretes:
                try:
                    if _prendre(envoi, noms[envoi["pid"]]):
                        _refaire_couverture(load_db(), "video")
                except Exception as exc:  # noqa: BLE001 - une vidéo en échec ne bloque pas les autres
                    _videos_en_pause[envoi["id"]] = time.monotonic() + NOUVEL_ESSAI_VIDEO
                    souci = _expliquer(exc)
                    _journal("vidéo de {} : {}".format(noms[envoi["pid"]], souci))
                _etat["videos"] -= 1
        finally:
            _etat["videos"], _etat["erreur_video"] = 0, souci
            _atelier.release()
        relever_bientot()

    threading.Thread(target=travailler, name="courrier-videos", daemon=True).start()


def relever():
    """Un passage complet. Renvoie (ok, message) et ne lève jamais."""
    _url, _cle, manque = config()
    if manque:
        return False, "Il manque dans .env : " + ", ".join(manque)
    with _passage:
        nouvelles, photos, soucis, videos = 0, 0, [], []
        try:
            _publier_proches()
            _vider_sortie()
            attente = [e for e in _json("GET", "/pc/attente")["envois"] if _valide(e)]
            noms = {p["pid"]: p["nom"] for p in proches(load_db())}
            for envoi in attente:
                try:
                    # Lien coupé après l'envoi : il ne doit plus arriver.
                    if envoi["pid"] not in noms:
                        update_db(lambda db: _noter_sortie(
                            db, envoi["id"], envoi["pid"], retire=True, ligne=envoi.get("ligne")))
                    elif envoi["genre"] == "video":
                        videos.append(envoi)
                    elif _prendre(envoi, noms[envoi["pid"]]):
                        nouvelles += 1
                        photos += envoi["genre"] == "photo" and not envoi.get("ligne")
                except Exception as exc:  # noqa: BLE001 - un envoi en échec ne bloque pas les autres
                    soucis.append(str(exc))
            _lancer_videos(videos, noms)
            if photos:
                _refaire_couverture(load_db())
            _vider_sortie()
        except Exception as exc:  # noqa: BLE001 - réseau, Cloudflare, disque : on réessaiera
            soucis.append(_expliquer(exc))
        _etat["dernier"] = datetime.now().strftime("%d/%m/%Y à %H:%M")
        souci = " ; ".join(dict.fromkeys(soucis))
        if souci and souci != _etat["erreur"]:
            _journal(souci)      # une seule ligne par panne, pas une par minute
        _etat["erreur"] = souci
    if souci:
        return False, souci
    message = "{} nouveauté{}.".format(nouvelles, "s" if nouvelles > 1 else "")
    if _etat["videos"]:
        message += " Une vidéo se prépare, elle arrivera dans quelques minutes."
    return True, message


def _expliquer(exc):
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 401:
            return "Cloudflare refuse la clé : FAMILLE_CLE et PC_CLE doivent être identiques."
        if exc.code == 503:
            return ("Cloudflare n'a pas la clé : dans cloudflare/photos-famille, lance "
                    "« npx wrangler@4 secret put PC_CLE » et colle la valeur de FAMILLE_CLE (32 caractères au moins).")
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
        generer_voix()
        while True:
            _reveil.clear()
            relever()
            _reveil.wait(INTERVALLE_SECONDES)

    thread = threading.Thread(target=boucle, name="courrier", daemon=True)
    thread.start()
    return thread
