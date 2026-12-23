"""Vidéos et vocaux de téléphone → fichiers que l'app de Manon lit à coup sûr (ffmpeg)."""

import os
import re
import shutil
import subprocess
import sys

from services.voix_famille import ffmpeg_exe

COTE_VIDEO = 1920
VOCAL_MAX_SECONDES = 10 * 60
CONVERSION_MAX_SECONDES = 2 * 3600

_VOLUME = "loudnorm=I=-16:TP=-1.5:LRA=11"


class MediaIllisible(Exception):
    """Le fichier n'est pas quelque chose qu'on sait ouvrir."""


class FfmpegAbsent(Exception):
    def __init__(self):
        super().__init__("ffmpeg n'est pas installé : vidéos et vocaux laissés en attente. "
                         "Relance l'app avec internet, le lanceur l'installe.")


def _ffmpeg(arguments, timeout):
    exe = ffmpeg_exe()
    if not exe:
        raise FfmpegAbsent()
    options = {}
    if sys.platform == "win32":
        # Sans fenêtre noire, et sans ralentir les jeux de Manon.
        options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
    return subprocess.run(
        [exe, "-hide_banner", "-nostdin", "-y"] + arguments, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout,
        encoding="utf-8", errors="replace", **options)


def _convertir(arguments, destination, timeout):
    """Renvoie ce que ffmpeg a écrit, ou lève MediaIllisible."""
    try:
        fini = _ffmpeg(arguments + [destination], timeout)
    except subprocess.TimeoutExpired as exc:
        raise MediaIllisible("conversion trop longue") from exc
    if fini.returncode != 0 or not os.path.isfile(destination) or not os.path.getsize(destination):
        if shutil.disk_usage(os.path.dirname(destination)).free < 50 * 1024 * 1024:
            raise OSError("le disque est plein")
        lignes = fini.stderr.strip().splitlines()
        raise MediaIllisible(lignes[-1] if lignes else "conversion impossible")
    return fini.stderr


def _duree(texte):
    """La durée réellement écrite : un vocal de téléphone n'annonce pas toujours la sienne."""
    temps = re.findall(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)", texte)
    if not temps:
        return 0.0
    heures, minutes, secondes = temps[-1]
    return int(heures) * 3600 + int(minutes) * 60 + float(secondes)


def vocal(source, destination):
    """→ M4A mono, à un volume égal d'une personne à l'autre. Renvoie la durée en secondes."""
    texte = _convertir(
        ["-i", source, "-map", "0:a:0", "-t", str(VOCAL_MAX_SECONDES), "-map_metadata", "-1",
         "-af", _VOLUME, "-ac", "1", "-ar", "44100", "-c:a", "aac", "-b:a", "96k",
         "-movflags", "+faststart", "-f", "mp4"],
        destination, 600)
    duree = _duree(texte)
    if duree < 0.3:
        raise MediaIllisible("vocal vide")
    return round(duree, 1)


def _decrire(source):
    """La ligne « Video: » de ffmpeg pour la vraie vidéo du fichier (pas une pochette)."""
    texte = _ffmpeg(["-i", source], 120).stderr
    ligne = next((l for l in texte.splitlines() if "Video:" in l and "attached pic" not in l), "")
    if not ligne:
        raise MediaIllisible("pas d'image dans cette vidéo")
    return ligne


def _copiable(ligne):
    """Déjà lisible par Chrome, et pas plus grande que l'écran : inutile de la recalculer."""
    taille = re.search(r"\b(\d{2,5})x(\d{2,5})\b", ligne)
    return bool("Video: h264" in ligne and re.search(r"\byuvj?420p\b", ligne) and taille
                and max(int(taille.group(1)), int(taille.group(2))) <= COTE_VIDEO)


def video(source, destination):
    """→ MP4 H.264, sans le lieu ni l'appareil."""
    ligne = _decrire(source)
    entree = ["-i", source, "-map", "0:V:0", "-map", "0:a:0?", "-map_metadata", "-1", "-map_chapters", "-1"]
    son = ["-c:a", "aac", "-b:a", "128k", "-ac", "2"]
    sortie = son + ["-movflags", "+faststart", "-f", "mp4"]
    if _copiable(ligne):
        try:
            _convertir(entree + ["-c:v", "copy"] + sortie, destination, CONVERSION_MAX_SECONDES)
            return
        except MediaIllisible:
            pass        # on la recalcule

    cadre = ("scale=w='min({0},iw)':h='min({0},ih)':force_original_aspect_ratio=decrease"
             ":force_divisible_by=2").format(COTE_VIDEO)
    filtres = [cadre + ",format=yuv420p"]
    if re.search(r"arib-std-b67|smpte2084", ligne):
        # Vidéo HDR d'iPhone : sans cette étape, les couleurs sont fades.
        filtres.insert(0, cadre + ",zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,"
                       "tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p")
    # La moitié du processeur : Manon joue peut-être en même temps.
    fils = str(max(1, (os.cpu_count() or 2) // 2))
    for essai, filtre in enumerate(filtres):
        try:
            _convertir(
                ["-threads", fils, "-filter_threads", fils] + entree
                + ["-vf", filtre, "-fpsmax", "30", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                   "-threads", fils] + sortie,
                destination, CONVERSION_MAX_SECONDES)
            return
        except MediaIllisible:
            if essai == len(filtres) - 1:
                raise


def image_de(source, destination):
    """Une image de la vidéo, pour la couverture de l'album."""
    for instant in ("1", "0"):
        try:
            _convertir(["-ss", instant, "-i", source, "-frames:v", "1", "-f", "image2", "-c:v", "mjpeg"],
                       destination, 120)
            return
        except MediaIllisible:
            if instant == "0":
                raise
