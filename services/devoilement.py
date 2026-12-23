"""Préparer la nouvelle version sur le PC de Manon, puis tout lui dévoiler d'un coup.

Deux dossiers côte à côte :
- l'ancien, celui que Manon utilise : il reste tel quel jusqu'au bouton ;
- le nouveau (celui-ci) : sa propre copie des données, ouverte par Martin sur le port 5001.

Le bouton de /admin/devoiler ne fait que changer les lanceurs de l'ancien dossier :
au lancement suivant, ils ouvrent la nouvelle version, qui reprend d'abord ce que
Manon a fait entre-temps dans l'ancienne (niveaux, records, calendrier, journal).

Tout l'état est dans le dossier devoilement/ (hors git) :
- en-preparation : ce fichier existe tant que Manon ne doit rien voir (lu aussi par les .bat) ;
- etat.json : dossier de l'ancienne version, dates, dernier souci ;
- base.json : les données de l'ancienne version à la dernière reprise ;
- lanceurs/ : les lanceurs d'origine, pour revenir en arrière.
"""

import copy
import json
import os
import shutil
import tempfile
import threading
from datetime import datetime

from config_ia import BASE_DIR, database_path
from services import storage

PORT = 5000
PORT_PREPARATION = 5001

# Dossiers de static/ livrés avec le code ou refabriqués : jamais repris de l'ancienne version.
STATIC_DU_CODE = {"css", "js", "img", "cache"}
# Gros fichiers que l'app ne réécrit jamais : un lien suffit, sans prendre de place.
STATIC_EN_LIEN = {"music", "videos"}

REDIRECTIONS = {False: ("noel.bat", "Lancer-Manon-Soeur.bat"),
                True: ("noel-martin.bat", "Lancer-Manon-Martin.bat")}

_verrou = threading.Lock()
_copie = {"en_cours": False, "faits": 0, "total": 0, "erreur": ""}


# ---------- État ----------

def _dossier():
    return os.path.join(BASE_DIR, "devoilement")


def _fichier(nom):
    return os.path.join(_dossier(), nom)


def _marque():
    return _fichier("en-preparation")


def lire_etat():
    try:
        with open(_fichier("etat.json"), "r", encoding="utf-8") as handle:
            etat = json.load(handle)
        return etat if isinstance(etat, dict) else {}
    except (OSError, ValueError):
        return {}


def _noter(**champs):
    etat = lire_etat()
    etat.update(champs)
    storage.atomic_write_json(_fichier("etat.json"), etat)
    return etat


def en_preparation():
    """Vrai tant que Manon utilise encore l'ancienne version."""
    return os.path.exists(_marque())


def phase():
    """« normale », « a_preparer », « preparation » ou « devoile »."""
    ancien = lire_etat().get("ancien")
    if en_preparation():
        return "preparation" if ancien else "a_preparer"
    return "devoile" if ancien else "normale"


def port():
    return PORT_PREPARATION if en_preparation() else PORT


def copie_en_cours():
    return dict(_copie)


def _maintenant():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _marquer():
    os.makedirs(_dossier(), exist_ok=True)
    with open(_marque(), "w", encoding="utf-8") as handle:
        handle.write("Manon ne voit pas encore cette version. Ne pas effacer ce fichier.\n")


def initialiser():
    """Au démarrage : un dossier tout neuf, sans données, commence en préparation."""
    if not os.path.exists(database_path()) and not lire_etat():
        _marquer()


# ---------- Préparer ----------

def _lire_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("database.json n'est pas lisible.")
    return data


def _est_une_app(dossier):
    return all(os.path.isfile(os.path.join(dossier, nom)) for nom in ("app.py", "database.json"))


def _meme_dossier(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


def candidats():
    """Les autres copies de l'app rangées à côté de celle-ci."""
    parent = os.path.dirname(BASE_DIR)
    try:
        noms = sorted(os.listdir(parent))
    except OSError:
        return []
    dossiers = [os.path.join(parent, nom) for nom in noms]
    return [d for d in dossiers if _est_une_app(d) and not _meme_dossier(d, BASE_DIR)]


def lanceurs(ancien):
    """Les .bat de l'ancien dossier qui démarrent l'app : [(chemin, pour_martin)]."""
    trouves = []
    for nom in sorted(os.listdir(ancien)):
        chemin = os.path.join(ancien, nom)
        if not nom.lower().endswith(".bat") or not os.path.isfile(chemin):
            continue
        with open(chemin, "rb") as handle:
            if b"app.py" in handle.read():
                trouves.append((chemin, "martin" in nom.lower()))
    return trouves


def verifier(ancien):
    """Ce qui empêcherait le bouton de marcher le jour J. Texte vide : tout va bien."""
    if not ancien or not os.path.isabs(ancien) or not os.path.isdir(ancien):
        return "Ce dossier n'existe pas."
    if _meme_dossier(ancien, BASE_DIR):
        return "C'est le dossier de la nouvelle version. Choisis celui que Manon utilise."
    if not _est_une_app(ancien):
        return "Il manque app.py ou database.json dans ce dossier."
    try:
        _lire_json(os.path.join(ancien, "database.json"))
        trouves = lanceurs(ancien)
        if not any(not pour_martin for _chemin, pour_martin in trouves):
            return "Je ne trouve pas le lanceur de Manon (.bat) dans ce dossier."
        for chemin, _pour_martin in trouves:
            with open(chemin, "r+b"):
                pass
        fd, essai = tempfile.mkstemp(dir=ancien, prefix=".essai-")
        os.close(fd)
        os.remove(essai)
    except ValueError:
        return "Le database.json de ce dossier n'est pas lisible."
    except OSError as exc:
        return "Windows refuse l'accès à ce dossier ({}).".format(exc.strerror or exc)
    return ""


def _fichiers_a_reprendre(ancien, avec_inbox):
    """[(source, destination, lien_possible)] : médias et voix absents du nouveau dossier."""
    racines = [("static", os.path.join(ancien, "static")), ("voice_data", os.path.join(ancien, "voice_data"))]
    liste = []
    for nom, racine in racines:
        for dossier, sous_dossiers, fichiers in os.walk(racine):
            relatif = os.path.relpath(dossier, racine)
            haut = "" if relatif == "." else relatif.split(os.sep)[0]
            if nom == "static" and not haut:
                sous_dossiers[:] = [s for s in sous_dossiers if s not in STATIC_DU_CODE
                                    and (avec_inbox or not s.startswith("inbox_"))]
            for fichier in fichiers:
                source = os.path.join(dossier, fichier)
                cible = os.path.join(BASE_DIR, nom, os.path.relpath(source, racine))
                if not os.path.exists(cible):
                    liste.append((source, cible, nom == "static" and haut in STATIC_EN_LIEN))
    return liste


def _copier(source, cible):
    os.makedirs(os.path.dirname(cible), exist_ok=True)
    tmp = cible + ".copie"
    try:
        shutil.copy2(source, tmp)
        os.replace(tmp, cible)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _reprendre_fichiers(ancien, avec_inbox, progres=None):
    a_copier = []
    faits = 0
    fichiers = _fichiers_a_reprendre(ancien, avec_inbox)
    if progres is not None:
        progres["total"] = len(fichiers)
    for source, cible, lien in fichiers:
        if lien:
            try:
                os.makedirs(os.path.dirname(cible), exist_ok=True)
                os.link(source, cible)
                faits += 1
                if progres is not None:
                    progres["faits"] = faits
                continue
            except OSError:
                pass    # autre disque, ou format sans liens : vraie copie
        a_copier.append((source, cible))
    besoin = sum(os.path.getsize(source) for source, _cible in a_copier)
    if besoin + 500 * 1024 * 1024 > shutil.disk_usage(BASE_DIR).free:
        raise ValueError("Pas assez de place sur le disque : il faut {:.1f} Go.".format(besoin / 1024 ** 3 + 0.5))
    for source, cible in a_copier:
        _copier(source, cible)
        faits += 1
        if progres is not None:
            progres["faits"] = faits


def _reprendre_journal(ancien):
    """Ajoute les clics de l'ancienne version, sans doublon : le rapport reste complet."""
    source = os.path.join(ancien, "logs", "clicks")
    if not os.path.isdir(source):
        return
    cible = os.path.join(BASE_DIR, "logs", "clicks")
    os.makedirs(cible, exist_ok=True)
    for nom in os.listdir(source):
        if not nom.endswith(".jsonl"):
            continue
        with open(os.path.join(source, nom), "r", encoding="utf-8", errors="replace") as handle:
            lignes = handle.read().splitlines()
        deja = set()
        chemin = os.path.join(cible, nom)
        if os.path.exists(chemin):
            with open(chemin, "r", encoding="utf-8", errors="replace") as handle:
                deja = set(handle.read().splitlines())
        manquantes = [ligne for ligne in lignes if ligne and ligne not in deja]
        if manquantes:
            with open(chemin, "a", encoding="utf-8") as handle:
                handle.write("\n".join(manquantes) + "\n")


def _preparer(ancien, progres):
    _reprendre_fichiers(ancien, avec_inbox=True, progres=progres)
    _reprendre_journal(ancien)
    env = os.path.join(ancien, ".env")
    if os.path.exists(env) and not os.path.exists(os.path.join(BASE_DIR, ".env")):
        _copier(env, os.path.join(BASE_DIR, ".env"))
    data = _lire_json(os.path.join(ancien, "database.json"))
    storage.atomic_write_json(_fichier("base.json"), data)
    storage.atomic_write_json(database_path(), data)
    _noter(ancien=ancien, prepare_le=_maintenant(), devoile_le=None, erreur="")


def preparer(ancien):
    """Copie les données de Manon ici, en arrière-plan. L'ancien dossier n'est que lu."""
    ancien = os.path.normpath(str(ancien or "").strip().strip('"'))
    if phase() != "a_preparer":
        raise ValueError("La préparation est déjà faite.")
    souci = verifier(ancien)
    if souci:
        raise ValueError(souci)
    if not _verrou.acquire(blocking=False):
        raise ValueError("La copie est déjà en cours.")
    _copie.update(en_cours=True, faits=0, total=0, erreur="")

    def travailler():
        try:
            _preparer(ancien, _copie)
        except Exception as exc:  # noqa: BLE001 - affiché dans l'admin, on peut recommencer
            _copie["erreur"] = str(exc) or exc.__class__.__name__
        finally:
            _copie["en_cours"] = False
            _verrou.release()

    thread = threading.Thread(target=travailler, name="devoilement-copie", daemon=True)
    thread.start()
    return thread


def commencer_sans_ancienne(data):
    """Pas d'ancienne version sur ce PC : l'app démarre normalement, avec des données vides."""
    if phase() != "a_preparer":
        raise ValueError("Cette app a déjà ses données.")
    if not os.path.exists(database_path()):
        storage.atomic_write_json(database_path(), data)
    os.remove(_marque())


# ---------- Dévoiler, revenir en arrière ----------

def _tete(contenu, commande):
    """Remplace le début d'un .bat par `commande`, sans décaler la suite d'un seul octet.

    Windows relit un .bat au fur et à mesure : si le lanceur tourne encore (app ouverte),
    il doit retrouver la suite, dont la fermeture de session, exactement à sa place.
    """
    commande = commande.encode("ascii")
    fin = 0
    while fin < len(commande) + 2:
        saut = contenu.find(b"\n", fin)
        if saut < 0:
            raise ValueError("Ce lanceur est trop court pour être modifié.")
        fin = saut + 1
    saut = b"\r\n" if contenu[:fin].endswith(b"\r\n") else b"\n"
    return commande.ljust(fin - len(saut)) + saut


def _ecrire_debut(chemin, octets):
    with open(chemin, "r+b") as handle:
        handle.write(octets)


def _ecrire_redirection(ancien, pour_martin):
    nom, lanceur = REDIRECTIONS[pour_martin]
    cible = os.path.join(BASE_DIR, lanceur).replace("%", "%%")
    # Code 1 (nouvelle version absente ou en panne) : l'ancien lanceur continue avec l'ancienne.
    lignes = ["@echo off", "chcp 65001 >nul", 'if not exist "{}" exit /b 1'.format(cible),
              'call "{}"'.format(cible), "exit /b %errorlevel%", ""]
    with open(os.path.join(ancien, nom), "w", encoding="utf-8", newline="") as handle:
        handle.write("\r\n".join(lignes))
    return '@call "%~dp0{}"&&exit /b'.format(nom)


def _remettre_lanceurs(ancien):
    dossier = _fichier("lanceurs")
    if os.path.isdir(dossier):
        for nom in os.listdir(dossier):
            chemin = os.path.join(ancien, nom)
            with open(os.path.join(dossier, nom), "rb") as handle:
                original = handle.read()
            if os.path.exists(chemin):
                _ecrire_debut(chemin, original)
    for nom, _lanceur in REDIRECTIONS.values():
        chemin = os.path.join(ancien, nom)
        if os.path.exists(chemin):
            os.remove(chemin)


def devoiler():
    """Le bouton. Manon a la nouvelle version au prochain lancement."""
    if phase() != "preparation":
        raise ValueError("Il n'y a rien à dévoiler.")
    ancien = lire_etat()["ancien"]
    souci = verifier(ancien)
    if souci:
        raise ValueError(souci)
    sauvegarde = _fichier("lanceurs")
    shutil.rmtree(sauvegarde, ignore_errors=True)
    os.makedirs(sauvegarde)
    try:
        for chemin, pour_martin in lanceurs(ancien):
            commande = _ecrire_redirection(ancien, pour_martin)
            with open(chemin, "rb") as handle:
                contenu = handle.read()
            debut = _tete(contenu, commande)
            with open(os.path.join(sauvegarde, os.path.basename(chemin)), "wb") as handle:
                handle.write(contenu)
            _ecrire_debut(chemin, debut)
        _noter(devoile_le=_maintenant(), ouvert_le=None, erreur="")
        os.remove(_marque())
    except Exception as exc:
        _remettre_lanceurs(ancien)
        _noter(devoile_le=None)
        if isinstance(exc, OSError):
            raise ValueError("Windows refuse de modifier le lanceur ({}).".format(exc.strerror or exc)) from exc
        raise


def annuler():
    """Manon retrouve l'ancienne version au prochain lancement. Rien n'est effacé ici."""
    if phase() != "devoile":
        raise ValueError("La nouvelle version n'est pas encore dévoilée.")
    try:
        _marquer()
        _remettre_lanceurs(lire_etat()["ancien"])
    except OSError as exc:
        raise ValueError("Windows refuse de modifier le lanceur ({}).".format(exc.strerror or exc)) from exc
    _noter(devoile_le=None)


# ---------- Reprendre ce que Manon a fait entre-temps ----------

_ABSENT = object()


def _cle_de(*listes):
    """Le champ qui identifie les éléments (id, slug ou name), ou None."""
    elements = [e for liste in listes for e in liste]
    if not elements or not all(isinstance(e, dict) for e in elements):
        return None
    return next((cle for cle in ("id", "slug", "name")
                 if all(isinstance(e.get(cle), (int, str)) for e in elements)), None)


def _fusion_listes(base, ancien, nouveau):
    cle = _cle_de(base, ancien, nouveau)
    if cle is None:
        return nouveau + [e for e in ancien if e not in base and e not in nouveau]
    dans_base = {e[cle]: e for e in base}
    dans_ancien = {e[cle]: e for e in ancien}
    resultat = []
    for element in nouveau:
        avant = dans_base.get(element[cle])
        if avant is None or avant.get("path") != element.get("path"):
            resultat.append(element)            # ajouté pendant la préparation
        elif element[cle] in dans_ancien:
            resultat.append(fusionner(avant, dans_ancien[element[cle]], element))
        elif element != avant:
            resultat.append(element)            # effacé là-bas, mais modifié ici : on garde
    pris = {e[cle] for e in resultat}
    for element in ancien:
        if element[cle] in dans_base or element in resultat:
            continue
        if element[cle] in pris:
            if not isinstance(element[cle], int):
                continue
            # Le même numéro a servi des deux côtés pour deux choses différentes.
            numeros = [n for n in pris if isinstance(n, int)]
            element = dict(element, **{cle: max(numeros) + 1})
        pris.add(element[cle])
        resultat.append(element)
    return resultat


def fusionner(base, ancien, nouveau):
    """Applique à `nouveau` ce qui a changé dans `ancien` depuis `base`.

    Un réglage changé des deux côtés garde la valeur de la nouvelle version.
    """
    if ancien is _ABSENT and nouveau is _ABSENT:
        return _ABSENT
    if ancien is not _ABSENT and ancien == base:
        return nouveau
    if ancien is _ABSENT and base is _ABSENT:
        return nouveau
    if nouveau is not _ABSENT and nouveau == base:
        return ancien
    if nouveau is _ABSENT:
        return ancien if base is _ABSENT else _ABSENT
    if ancien is _ABSENT:
        return nouveau
    if isinstance(ancien, dict) and isinstance(nouveau, dict):
        avant = base if isinstance(base, dict) else {}
        resultat = {}
        for cle in list(nouveau) + [c for c in ancien if c not in nouveau]:
            valeurs = [d.get(cle, _ABSENT) for d in (avant, ancien, nouveau)]
            if cle == "best_score" and all(isinstance(v, (int, float)) for v in valeurs[1:]):
                resultat[cle] = max(valeurs[1:])
                continue
            valeur = fusionner(*valeurs)
            if valeur is not _ABSENT:
                resultat[cle] = valeur
        return resultat
    if isinstance(ancien, list) and isinstance(nouveau, list):
        return _fusion_listes(base if isinstance(base, list) else [], ancien, nouveau)
    return nouveau


def reprendre():
    """À chaque démarrage après le dévoilement : ce que l'ancienne version a de nouveau.

    Le plus souvent rien, sauf au tout premier. Un souci ici n'empêche jamais l'app de s'ouvrir.
    """
    if phase() != "devoile":
        return False
    ancien = lire_etat()["ancien"]
    try:
        data = _lire_json(os.path.join(ancien, "database.json"))
        base = _lire_json(_fichier("base.json"))
        if not lire_etat().get("ouvert_le"):
            _noter(ouvert_le=_maintenant())
        if data == base:
            return False
        _reprendre_fichiers(ancien, avec_inbox=False)
        _reprendre_journal(ancien)
        nouveau = storage.load_db()
        storage.atomic_write_json(_fichier("avant-reprise.json"), nouveau)
        storage.atomic_write_json(database_path(), fusionner(base, data, copy.deepcopy(nouveau)))
        storage.atomic_write_json(_fichier("base.json"), data)
        _noter(repris_le=_maintenant(), erreur="")
        return True
    except Exception as exc:  # noqa: BLE001 - Manon doit pouvoir ouvrir son app quoi qu'il arrive
        try:
            _noter(erreur="Les derniers progrès de Manon n'ont pas été repris : {}".format(exc))
        except OSError:
            pass
        return False
