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

AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".opus", ".webm", ".aac", ".mpeg", ".mpga"}
MAX_OCTETS = 12 * 1024 * 1024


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
    for ligne in lignes_pour(prenom):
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
        "ranges": len(items),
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


def convertir_en_wav(name, data):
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
        audio = _ffmpeg_vers_wav(exe, name, bytes(data))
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


def _ffmpeg_vers_wav(exe, name, data):
    suffix = _extension(name) or ".bin"
    with tempfile.TemporaryDirectory() as tmp:
        source = os.path.join(tmp, "vocal" + suffix)
        dest = os.path.join(tmp, "vocal.wav")
        with open(source, "wb") as handle:
            handle.write(data)
        proc = subprocess.run(
            [exe, "-y", "-i", source, "-ac", "1", "-ar", "22050", dest],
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
    items = {}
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
        filename = ligne["id"] + ".wav"
        dest = os.path.join(dossier, filename)
        tmp = dest + ".tmp"
        with open(tmp, "wb") as handle:
            handle.write(audio)
        os.replace(tmp, dest)
        items[ligne["id"]] = {
            "text": ligne["text"],
            "file": filename,
            "source": fichier["name"],
            "mtime": fichier["mtime"],
        }
    keep = {item["file"] for item in items.values()}
    for name in os.listdir(dossier):
        if name.endswith(".wav") and name not in keep:
            try:
                os.remove(os.path.join(dossier, name))
            except OSError:
                pass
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
    return {
        "prenom": prenom,
        "ranges": len(items),
        "total": len(lignes),
        "erreurs": erreurs,
        "en_trop": en_trop,
        "ignores": [],
    }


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
