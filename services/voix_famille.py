"""Vocaux de la famille, un dossier par envoi, rangés dans l'ordre des phrases.

Le plus ancien fichier du dossier devient la première phrase, le suivant la
deuxième, et ainsi de suite. La liste est celle qu'on demande d'enregistrer.
"""

import io
import json
import os
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime

from config_ia import BASE_DIR
from services.catalog import word_slug
from services.personnes import _clean, _key, parse_prenoms

# Un vocal par ligne, dans l'ordre où la famille les enregistre.
# {prenom} est remplacé par le prénom du dossier.
LIGNES = (
    ("prenom", "C'est {prenom}."),
    ("bravo", "Bravo Manon !"),
    ("bravo_continue", "Bravo Manon, continue comme ça."),
    ("que_veux_tu", "Que veux-tu faire aujourd'hui ?"),
    ("lieu_compter", "Avec quoi veux-tu compter aujourd'hui ?"),
    ("repete", "Répète après moi."),
    ("n-1", "Un !"),
    ("n-2", "Deux !"),
    ("n-3", "Trois !"),
    ("n-4", "Quatre !"),
    ("n-5", "Cinq !"),
    ("donne-1", "Donne-moi un !"),
    ("donne-2", "Donne-moi deux !"),
    ("donne-3", "Donne-moi trois !"),
    ("donne-4", "Donne-moi quatre !"),
    ("donne-5", "Donne-moi cinq !"),
    ("bien-1", "C'est bien, il y en a un !"),
    ("bien-2", "C'est bien, il y en a deux !"),
    ("bien-3", "C'est bien, il y en a trois !"),
    ("bien-4", "C'est bien, il y en a quatre !"),
    ("bien-5", "C'est bien, il y en a cinq !"),
    ("attention", "Attention, les ballons touchent le plafond. Éclate les ballons !"),
    ("merci", "Merci."),
    ("menu_calendrier", "Calendrier"),
    ("menu_histoire", "Histoire"),
    ("menu_ecriture", "Écriture"),
    ("menu_compter", "Compter"),
    ("menu_memory", "Memory"),
    ("menu_musique", "Musique"),
    ("menu_photo", "Photo"),
    ("menu_video", "Vidéo"),
    ("menu_jeux", "Jeux"),
)

# Phrases qu'un proche enregistre une par une depuis son lien (services/courrier.py).
# « coucou » reste hors de LIGNES : l'ajouter décalerait l'import par ordre d'arrivée.
LIGNES_DU_LIEN = {"prenom": "C'est {prenom}.", "coucou": "Coucou Manon !"}

# Coupe les blancs avant et après la voix, et met tout le monde au même volume.
_BLANC = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1"
FILTRE_PRISE = "{0},areverse,{0},areverse,loudnorm=I=-16:TP=-1.5:LRA=11".format(_BLANC)

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".webm", ".aac", ".mpeg", ".mpga"}
MAX_OCTETS = 12 * 1024 * 1024


class PriseInutilisable(ValueError):
    """On n'entend rien dans cet enregistrement."""


def lignes_pour(prenom):
    nom = _clean(prenom) or "quelqu'un"
    return [{"id": ligne_id, "text": texte.format(prenom=nom)} for ligne_id, texte in LIGNES]


def lignes_affichees():
    return [texte.format(prenom="[prénom]") for _ligne_id, texte in LIGNES]


def audio_root():
    override = os.environ.get("MANON_PERSONNES_AUDIO")
    if override:
        return override
    return os.path.join(BASE_DIR, "static", "audio", "personnes")


def _dossier(prenom):
    slug = word_slug(_clean(prenom))
    if not slug or slug == "mot" or not slug.isalnum():
        raise ValueError("Prénom inutilisable.")
    return os.path.join(audio_root(), slug), slug


def _lire_manifest(prenom):
    try:
        dossier, _slug = _dossier(prenom)
    except ValueError:
        return None
    path = os.path.join(dossier, "manifest.json")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def prenoms_enregistres():
    root = audio_root()
    if not os.path.isdir(root):
        return []
    found = {}
    for slug in os.listdir(root):
        path = os.path.join(root, slug, "manifest.json")
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError):
            continue
        name = _clean((data or {}).get("prenom"))
        if name:
            found.setdefault(_key(name), name)
    return sorted(found.values(), key=_key)


def prises_de(prenom):
    """Lignes déjà rangées pour ce prénom, avec une URL si le wav est là."""
    manifest = _lire_manifest(prenom) or {}
    items = manifest.get("items") if isinstance(manifest.get("items"), dict) else {}
    try:
        _dossier_path, slug = _dossier(prenom)
    except ValueError:
        return []
    prises = []
    coucou = {"id": "coucou", "text": LIGNES_DU_LIEN["coucou"]}
    for ligne in lignes_pour(prenom) + [coucou]:
        item = items.get(ligne["id"]) if isinstance(items.get(ligne["id"]), dict) else None
        url = ""
        if item and item.get("file"):
            full = os.path.join(_dossier_path, item["file"])
            if os.path.isfile(full):
                url = "/static/audio/personnes/{}/{}?v={}".format(
                    slug, item["file"], int(os.path.getmtime(full))
                )
        if not url:
            continue
        prises.append({
            "id": ligne["id"],
            "text": item.get("text") or ligne["text"],
            "url": url,
            "source": item.get("source") or "",
        })
    return prises


def compte_rendu(prenom):
    manifest = _lire_manifest(prenom) or {}
    items = manifest.get("items") if isinstance(manifest.get("items"), dict) else {}
    return {
        "ranges": sum(1 for ligne_id, _texte in LIGNES if ligne_id in items),
        "total": len(LIGNES),
        "erreurs": manifest.get("erreurs") if isinstance(manifest.get("erreurs"), list) else [],
        "en_trop": manifest.get("en_trop") if isinstance(manifest.get("en_trop"), list) else [],
    }


def url_prise(prenom, ligne_id):
    for prise in prises_de(prenom):
        if prise["id"] == ligne_id and prise["url"]:
            return prise["url"].split("?", 1)[0]
    return None


def _extension(name):
    return os.path.splitext(str(name or ""))[1].lower()


def _audio(name):
    return _extension(name) in AUDIO_EXT


def repartir(prenom, entrees):
    """Groupe les fichiers audio par personne.

    Un dossier simple va au prénom indiqué. Un dossier qui contient un
    sous-dossier par personne (Famille/Mamie/vocal.ogg) crée un groupe par
    sous-dossier. Les autres fichiers sont ignorés, sans décaler l'ordre.
    """
    force = _clean(prenom)
    groupes = {}
    ignores = []
    for entree in entrees or []:
        name = os.path.basename(str(entree.get("name") or entree.get("chemin") or ""))
        if not name or not _audio(name):
            if name:
                ignores.append(name)
            continue
        parts = [part for part in str(entree.get("chemin") or name).replace("\\", "/").split("/") if part and part != "."]
        if len(parts) >= 3:
            qui = _clean(parts[1])
        else:
            qui = force
        if not qui:
            ignores.append(name)
            continue
        groupes.setdefault(qui, []).append({
            "name": name,
            "mtime": _mtime(entree.get("mtime")),
            "data": entree.get("data") or b"",
        })
    for qui, fichiers in groupes.items():
        fichiers.sort(key=lambda item: (item["mtime"], item["name"].casefold()))
    return groupes, ignores


def _mtime(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def ffmpeg_exe():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
    except ImportError:
        return ""
    try:
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return ""


def convertir_en_wav(name, data, filtre=None):
    if not isinstance(data, (bytes, bytearray)) or len(data) < 16:
        raise ValueError("Fichier vide.")
    if len(data) > MAX_OCTETS:
        raise ValueError("Fichier trop lourd.")
    if _extension(name) == ".wav" and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        audio = bytes(data)
    else:
        exe = ffmpeg_exe()
        if not exe:
            raise ValueError("Ce vocal n'est pas un WAV, et aucun outil de conversion n'est installé.")
        audio = _ffmpeg_vers_wav(exe, name, bytes(data), filtre)
    try:
        with wave.open(io.BytesIO(audio), "rb") as handle:
            rate = handle.getframerate() or 1
            duration = handle.getnframes() / float(rate)
    except (wave.Error, EOFError) as exc:
        raise ValueError("WAV illisible.") from exc
    if duration < 0.08:
        raise ValueError("Vocal trop court.")
    if duration > 45:
        raise ValueError("Vocal trop long.")
    return audio


def _ffmpeg_vers_wav(exe, name, data, filtre=None):
    suffix = _extension(name) or ".bin"
    with tempfile.TemporaryDirectory() as tmp:
        source = os.path.join(tmp, "vocal" + suffix)
        dest = os.path.join(tmp, "vocal.wav")
        with open(source, "wb") as handle:
            handle.write(data)
        proc = subprocess.run(
            [exe, "-nostdin", "-y", "-i", source] + (["-af", filtre] if filtre else [])
            + ["-ac", "1", "-ar", "22050", dest],
            capture_output=True,
            timeout=60,
        )
        if proc.returncode != 0 or not os.path.isfile(dest):
            raise ValueError("Conversion impossible.")
        with open(dest, "rb") as handle:
            return handle.read()


def importer(prenom, entrees, connus=None):
    """Range les vocaux. L'ordre chronologique suit la liste des phrases."""
    groupes, ignores = repartir(prenom, entrees)
    if not groupes:
        raise ValueError("Aucun vocal dans ce dossier. Indique un prénom, ou un sous-dossier par personne.")
    canon = {}
    for known in connus or []:
        key = _key(known)
        if key and key not in canon:
            canon[key] = known
    resultats = []
    for qui, fichiers in groupes.items():
        nom = parse_prenoms(qui, list(canon.values()) or None)
        nom = nom[0] if nom else _clean(qui)
        if not nom:
            continue
        canon.setdefault(_key(nom), nom)
        resultats.append(_ranger(nom, fichiers))
    if ignores and resultats:
        resultats[0]["ignores"] = ignores
    return resultats


def _ranger(prenom, fichiers):
    lignes = lignes_pour(prenom)
    dossier, slug = _dossier(prenom)
    os.makedirs(dossier, exist_ok=True)
    # Un envoi incomplet ne doit pas effacer les phrases déjà enregistrées.
    items = _items(prenom)
    ranges = 0
    erreurs = []
    en_trop = []
    for index, fichier in enumerate(fichiers):
        if index >= len(lignes):
            en_trop.append(fichier["name"])
            continue
        ligne = lignes[index]
        try:
            audio = convertir_en_wav(fichier["name"], fichier["data"])
        except ValueError as exc:
            erreurs.append({"fichier": fichier["name"], "ligne": ligne["text"], "message": str(exc)})
            continue
        items[ligne["id"]] = _ecrire_wav(dossier, ligne, audio, fichier["name"], fichier["mtime"])
        ranges += 1
    _ecrire_manifest(prenom, items, erreurs, en_trop)
    return {
        "prenom": prenom,
        "ranges": ranges,
        "total": len(lignes),
        "erreurs": erreurs,
        "en_trop": en_trop,
        "ignores": [],
    }


def _items(prenom):
    items = (_lire_manifest(prenom) or {}).get("items")
    return dict(items) if isinstance(items, dict) else {}


def _ecrire_wav(dossier, ligne, audio, source, mtime):
    filename = ligne["id"] + ".wav"
    dest = os.path.join(dossier, filename)
    tmp = dest + ".tmp"
    with open(tmp, "wb") as handle:
        handle.write(audio)
    os.replace(tmp, dest)
    return {"text": ligne["text"], "file": filename, "source": source, "mtime": mtime}


def _ecrire_manifest(prenom, items, erreurs, en_trop):
    dossier, slug = _dossier(prenom)
    manifest = {
        "prenom": prenom,
        "slug": slug,
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "items": items,
        "erreurs": erreurs,
        "en_trop": en_trop,
    }
    path = os.path.join(dossier, "manifest.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, path)


def enregistrer_prise(prenom, ligne_id, data):
    """Une phrase dite depuis le lien du proche. Les autres phrases ne bougent pas."""
    from services.conversion import FfmpegAbsent
    if ligne_id not in LIGNES_DU_LIEN:
        raise PriseInutilisable("Phrase inconnue.")
    if not ffmpeg_exe():
        raise FfmpegAbsent()
    ligne = {"id": ligne_id, "text": LIGNES_DU_LIEN[ligne_id].format(prenom=_clean(prenom))}
    try:
        audio = convertir_en_wav("prise.bin", data, FILTRE_PRISE)
        dossier, _slug = _dossier(prenom)
    except ValueError as exc:
        raise PriseInutilisable(str(exc)) from exc
    os.makedirs(dossier, exist_ok=True)
    avant = _lire_manifest(prenom) or {}
    items = _items(prenom)
    items[ligne_id] = _ecrire_wav(dossier, ligne, audio, "téléphone", int(datetime.now().timestamp()))
    _ecrire_manifest(prenom, items, avant.get("erreurs") or [], avant.get("en_trop") or [])


def resume(resultats):
    morceaux = []
    for item in resultats or []:
        morceaux.append("{} : {} {} sur {}.".format(
            item["prenom"],
            item["ranges"],
            "vocal" if item["ranges"] == 1 else "vocaux",
            item["total"],
        ))
        if item.get("en_trop"):
            morceaux.append("{} fichier{} en trop, non attribués.".format(
                len(item["en_trop"]), "s" if len(item["en_trop"]) != 1 else ""
            ))
        for erreur in item.get("erreurs") or []:
            morceaux.append("{} n'a pas été rangé ({}) : {}.".format(
                erreur["fichier"], erreur["ligne"], erreur["message"]
            ))
    return " ".join(morceaux)
