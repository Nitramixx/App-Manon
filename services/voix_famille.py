"""La voix des proches : une phrase de data/phrases_famille.json par fichier.

Elles arrivent une par une depuis le lien de la personne (services/courrier.py).
"""

import io
import json
import os
import random
import shutil
import subprocess
import tempfile
import wave
from datetime import datetime

from config_ia import BASE_DIR
from services.catalog import word_slug
from services.personnes import _clean, _key

# La liste partagée avec la page des proches (cloudflare/photos-famille), dans l'ordre
# où la famille les enregistre. {prenom} est remplacé par le prénom de la personne.
with open(os.path.join(BASE_DIR, "data", "phrases_famille.json"), encoding="utf-8") as _handle:
    GROUPES = json.load(_handle)
LIGNES = tuple((phrase["id"], phrase["text"]) for groupe in GROUPES for phrase in groupe["phrases"])
_TEXTES = dict(LIGNES)
# Une voix ne sert dans Compter que si toute la série y est : jamais deux voix dans un comptage.
LIGNES_COMPTER = frozenset(
    phrase["id"] for groupe in GROUPES if groupe["id"] == "compter" for phrase in groupe["phrases"])

# Coupe les blancs avant et après la voix, et met tout le monde au même volume.
_BLANC = "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1"
FILTRE_PRISE = "{0},areverse,{0},areverse,loudnorm=I=-16:TP=-1.5:LRA=11".format(_BLANC)

MAX_OCTETS = 12 * 1024 * 1024


class PriseInutilisable(ValueError):
    """On n'entend rien dans cet enregistrement."""


def lignes_pour(prenom):
    nom = _clean(prenom) or "quelqu'un"
    return [{"id": ligne_id, "text": texte.format(prenom=nom)} for ligne_id, texte in LIGNES]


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


def voix_des_proches(connus=None):
    """{phrase: [{"prenom", "url"}]} : qui sait dire quoi. `connus` : prénoms des photos."""
    ecrits = {}
    for nom in connus or []:
        ecrits.setdefault(_key(nom), nom)
    trouvees = {}
    for prenom in prenoms_enregistres():
        for prise in prises_de(prenom):
            trouvees.setdefault(prise["id"], []).append(
                {"prenom": ecrits.get(_key(prenom), prenom), "url": prise["url"]})
    return trouvees


def voix_pour_compter(prenom=None):
    """{phrase: url} de `prenom`, ou de quelqu'un au hasard, si sa série est complète ; sinon {}."""
    series = []
    for nom in prenoms_enregistres():
        if prenom and _key(nom) != _key(prenom):
            continue
        urls = {prise["id"]: prise["url"] for prise in prises_de(nom)}
        if LIGNES_COMPTER <= set(urls):
            series.append(urls)
    return random.choice(series) if series else {}


def avancement(prises):
    """[{titre, faites, total}] : où en est la personne, groupe par groupe. `prises` vient de prises_de."""
    dites = {prise["id"] for prise in prises}
    return [{
        "titre": groupe["titre"],
        "faites": sum(1 for phrase in groupe["phrases"] if phrase["id"] in dites),
        "total": len(groupe["phrases"]),
    } for groupe in GROUPES]


def url_prise(prenom, ligne_id):
    for prise in prises_de(prenom):
        if prise["id"] == ligne_id and prise["url"]:
            return prise["url"].split("?", 1)[0]
    return None


def _extension(name):
    return os.path.splitext(str(name or ""))[1].lower()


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


def _ecrire_manifest(prenom, items):
    dossier, slug = _dossier(prenom)
    manifest = {
        "prenom": prenom,
        "slug": slug,
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "items": items,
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
    if ligne_id not in _TEXTES:
        raise PriseInutilisable("Phrase inconnue.")
    if not ffmpeg_exe():
        raise FfmpegAbsent()
    ligne = {"id": ligne_id, "text": _TEXTES[ligne_id].format(prenom=_clean(prenom))}
    try:
        audio = convertir_en_wav("prise.bin", data, FILTRE_PRISE)
        dossier, _slug = _dossier(prenom)
    except ValueError as exc:
        raise PriseInutilisable(str(exc)) from exc
    os.makedirs(dossier, exist_ok=True)
    items = _items(prenom)
    items[ligne_id] = _ecrire_wav(dossier, ligne, audio, "téléphone", int(datetime.now().timestamp()))
    _ecrire_manifest(prenom, items)
