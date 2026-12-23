"""Rapport hebdomadaire par e-mail (pour Martin).

Calculé sur les 7 derniers jours depuis logs/clicks/*.jsonl et database.json.
Pas de pièce jointe, pas d'IA. Envoi par SMTP Gmail (smtplib de la stdlib).

Variables d'environnement (.env) :
    REPORT_SMTP_USER      adresse Gmail qui envoie
    REPORT_SMTP_PASSWORD  mot de passe d'application Google (16 lettres)
    REPORT_TO             destinataire(s), séparés par des virgules
"""

import html
import json
import os
import smtplib
import ssl
import threading
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from email.message import EmailMessage

from config_ia import BASE_DIR, logs_clicks_dir
from services.storage import load_db, update_db

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587
INTERVALLE_JOURS = 7
COUPURE_SECONDES = 5 * 60      # une session s'arrête après 5 min sans clic
RETOUR_RAPIDE_SECONDES = 10    # retour accueil « très rapide »
SEUIL_ABANDONS = 3             # abandons d'une même activité qui méritent un signal
SEUIL_INDICES = 15             # clics sur l'ampoule des Cartes dans la semaine

ACTIVITES = (
    ("/puzzle", "Puzzle"),
    ("/memory", "Memory"),
    ("/games/ballons", "Ballons"),
    ("/games/voiture", "Voiture"),
    ("/games/chat", "Chat"),
    ("/games/solitaire", "Cartes"),
    ("/games/tri", "Trier les cartes"),
    ("/jeux/bulles", "Bulles"),
    ("/jeux", "Menu des jeux"),
    ("/ecole", "Menu École"),
    ("/regarder", "Menu Regarder"),
    ("/writing", "Écriture"),
    ("/compter", "Compter"),
    ("/photos", "Photos"),
    ("/courrier", "Courrier de la famille"),
    ("/music", "Musique"),
    ("/videos", "Vidéos"),
    ("/story", "Histoires"),
    ("/planning", "Calendrier"),
)
NOMS_JEUX = {
    "puzzle": "Puzzle", "memory": "Memory", "tri": "Trier les cartes",
    "cartes": "Cartes", "ballons": "Ballons",
}


def _log_line(message):
    """Journal local du rapport (logs/rapport.log), jamais affiché à Manon."""
    try:
        folder = os.path.join(BASE_DIR, "logs")
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        with open(os.path.join(folder, "rapport.log"), "a", encoding="utf-8") as handle:
            handle.write(stamp + " " + message + "\n")
    except OSError:
        pass


def activite(page):
    page = page or ""
    if page == "/" or page.startswith("/admin") or page.startswith("/api"):
        return None
    for prefix, name in ACTIVITES:
        if page.startswith(prefix):
            return name
    return None


def _parse_ts(event):
    for key in ("server_ts", "ts"):
        raw = event.get(key)
        if not raw:
            continue
        try:
            stamp = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            continue
        if stamp.tzinfo is None:
            stamp = stamp.astimezone()
        return stamp
    return None


def lire_evenements(debut, fin, folder=None):
    folder = folder or logs_clicks_dir()
    events = []
    if not os.path.isdir(folder):
        return events
    day = debut.date()
    while day <= fin.date():
        path = os.path.join(folder, day.strftime("%Y-%m-%d") + ".jsonl")
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as handle:
                for line in handle:
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    stamp = _parse_ts(event) if isinstance(event, dict) else None
                    if stamp and debut <= stamp <= fin:
                        event["_t"] = stamp
                        events.append(event)
        day += timedelta(days=1)
    events.sort(key=lambda item: item["_t"])
    return events


def calculer(events, db, precedent=None):
    """Chiffres du rapport. `precedent` = instantané des niveaux du rapport d'avant."""
    temps = Counter()
    jours = set()
    par_session = defaultdict(list)
    for event in events:
        if activite(event.get("page")) or event.get("page") == "/":
            jours.add(event["_t"].date())
        par_session[event.get("session_id") or "?"].append(event)

    retours_rapides = Counter()
    for session in par_session.values():
        for current, following in zip(session, session[1:]):
            gap = (following["_t"] - current["_t"]).total_seconds()
            name = activite(current.get("page"))
            if name and current.get("type") != "visibility_hidden" and 0 < gap <= COUPURE_SECONDES:
                temps[name] += gap
        visites = [e for e in session if e.get("type") == "page_view"]
        for current, following in zip(visites, visites[1:]):
            name = activite(current.get("page"))
            gap = (following["_t"] - current["_t"]).total_seconds()
            if name and name != "Menu des jeux" and following.get("page") in ("/", "/jeux") and gap <= RETOUR_RAPIDE_SECONDES:
                retours_rapides[name] += 1

    parties = defaultdict(Counter)
    score_ballons = 0
    indices = 0
    for event in events:
        data = event.get("data") or {}
        if event.get("type") == "partie":
            jeu = NOMS_JEUX.get(str(data.get("jeu")), str(data.get("jeu") or "?"))
            parties[jeu][str(data.get("resultat") or "?")] += 1
            try:
                if data.get("jeu") == "ballons":
                    score_ballons = max(score_ballons, int(data.get("score") or 0))
            except (TypeError, ValueError):
                pass
        if event.get("type") == "click" and event.get("target") == "jeu-cartes-indice":
            indices += 1

    niveaux = niveaux_actuels(db)
    signaux = []
    for jeu, counts in sorted(parties.items()):
        if counts.get("abandon", 0) >= SEUIL_ABANDONS:
            signaux.append("{} : {} abandons (et {} parties finies).".format(
                jeu, counts["abandon"], counts.get("fini", 0)))
    if indices >= SEUIL_INDICES:
        signaux.append("Cartes : {} appuis sur l'ampoule (indice).".format(indices))
    for name, count in retours_rapides.most_common():
        if count >= 3:
            signaux.append("{} : {} retours à l'accueil en moins de {} s.".format(
                name, count, RETOUR_RAPIDE_SECONDES))

    return {
        "minutes": {name: _duree(seconds) for name, seconds in temps.most_common()},
        "minutes_total": round(sum(temps.values()) / 60),
        "jours": len(jours),
        "preferees": [name for name, _ in temps.most_common(5)],
        "parties": {jeu: dict(counts) for jeu, counts in parties.items()
                    if counts.get("fini") or counts.get("abandon")},
        "indices_cartes": indices,
        "retours_rapides": dict(retours_rapides),
        "score_ballons_semaine": score_ballons,
        "niveaux": niveaux,
        "niveaux_avant": precedent or {},
        "signaux": signaux,
    }


def _duree(seconds):
    minutes = round(seconds / 60)
    return "moins d'1 min" if minutes < 1 else "{} min".format(minutes)


def niveaux_actuels(db):
    mots = db.get("mots") if isinstance(db.get("mots"), dict) else {}
    compter = db.get("compter") if isinstance(db.get("compter"), dict) else {}
    puzzle = db.get("puzzle_config") if isinstance(db.get("puzzle_config"), dict) else {}
    games = db.get("games_config") if isinstance(db.get("games_config"), dict) else {}
    ballons = games.get("ballons") if isinstance(games.get("ballons"), dict) else {}
    niveaux = {
        "Écriture (palier)": mots.get("palier") or "—",
        "Compter": "sait donner jusqu'à {}".format(compter.get("knower") or 0)
        if compter else "—",
        "Puzzle": "{0} × {0}".format(puzzle.get("level") or puzzle.get("difficulty") or 3),
        "Ballons (record)": int(ballons.get("best_score") or 0),
    }
    return niveaux


def _ligne_niveau(nom, valeur, avant):
    previous = avant.get(nom) if isinstance(avant, dict) else None
    if previous is None or previous == valeur:
        return "{} : {}".format(nom, valeur)
    return "{} : {} → {}".format(nom, previous, valeur)


def rediger(chiffres, debut, fin):
    """(sujet, texte, html)."""
    periode = "du {} au {}".format(debut.strftime("%d/%m"), fin.strftime("%d/%m/%Y"))
    sujet = "Manon : sa semaine {}".format(periode)
    lignes = ["Semaine de Manon, {}.".format(periode), ""]
    lignes.append("Jours d'utilisation : {} sur 7. Temps estimé : {} min.".format(
        chiffres["jours"], chiffres["minutes_total"]))
    lignes.append("")
    lignes.append("Temps par activité (estimé à partir des clics) :")
    if chiffres["minutes"]:
        for name, minutes in chiffres["minutes"].items():
            lignes.append("  - {} : {}".format(name, minutes))
    else:
        lignes.append("  (aucune activité cette semaine)")
    lignes.append("")
    if chiffres["preferees"]:
        lignes.append("Activités préférées : " + ", ".join(chiffres["preferees"]) + ".")
        lignes.append("")
    lignes.append("Niveaux :")
    for nom, valeur in chiffres["niveaux"].items():
        lignes.append("  - " + _ligne_niveau(nom, valeur, chiffres["niveaux_avant"]))
    if chiffres["score_ballons_semaine"]:
        lignes.append("  - Ballons, meilleur score de la semaine : {}".format(chiffres["score_ballons_semaine"]))
    lignes.append("")
    if chiffres["parties"]:
        lignes.append("Parties :")
        for jeu, counts in sorted(chiffres["parties"].items()):
            lignes.append("  - {} : {} finie(s), {} abandon(s)".format(
                jeu, counts.get("fini", 0), counts.get("abandon", 0)))
        lignes.append("")
    lignes.append("Signaux de blocage :")
    if chiffres["signaux"]:
        for signal in chiffres["signaux"]:
            lignes.append("  - " + signal)
    else:
        lignes.append("  Rien de particulier.")
    texte = "\n".join(lignes) + "\n"

    def esc(value):
        return html.escape(str(value))

    rows = "".join(
        "<tr><td>{}</td><td style='text-align:right;padding-left:16px'>{}</td></tr>".format(esc(n), esc(m))
        for n, m in chiffres["minutes"].items()
    ) or "<tr><td colspan='2'>Aucune activité cette semaine.</td></tr>"
    niveaux = "".join(
        "<li>{}</li>".format(esc(_ligne_niveau(n, v, chiffres["niveaux_avant"])))
        for n, v in chiffres["niveaux"].items()
    )
    parties = "".join(
        "<li>{} : {} finie(s), {} abandon(s)</li>".format(esc(j), c.get("fini", 0), c.get("abandon", 0))
        for j, c in sorted(chiffres["parties"].items())
    )
    signaux = "".join("<li>{}</li>".format(esc(s)) for s in chiffres["signaux"]) or "<li>Rien de particulier.</li>"
    corps = """<div style="font-family:Arial,sans-serif;font-size:15px;color:#222;max-width:560px">
<h2 style="color:#db2777">Semaine de Manon</h2>
<p>{periode}<br><strong>{jours}</strong> jour(s) d'utilisation sur 7 · <strong>{total}</strong> min (estimé)</p>
<h3>Temps par activité</h3><table style="border-collapse:collapse;min-width:260px">{rows}</table>
<h3>Activités préférées</h3><p>{pref}</p>
<h3>Niveaux</h3><ul>{niveaux}{ballons}</ul>
{parties_bloc}
<h3>Signaux de blocage</h3><ul>{signaux}</ul>
<p style="color:#888;font-size:12px">Envoyé automatiquement par l'app de Manon. Temps estimé à partir des clics (session coupée après 5 min sans clic).</p>
</div>""".format(
        periode=esc(periode), jours=chiffres["jours"], total=chiffres["minutes_total"], rows=rows,
        pref=esc(", ".join(chiffres["preferees"]) or "—"), niveaux=niveaux,
        ballons="<li>Ballons, meilleur score de la semaine : {}</li>".format(chiffres["score_ballons_semaine"])
        if chiffres["score_ballons_semaine"] else "",
        parties_bloc="<h3>Parties</h3><ul>{}</ul>".format(parties) if parties else "",
        signaux=signaux,
    )
    return sujet, texte, corps


def config_smtp():
    user = (os.environ.get("REPORT_SMTP_USER") or "").strip()
    password = (os.environ.get("REPORT_SMTP_PASSWORD") or "").replace(" ", "").strip()
    to = [addr.strip() for addr in (os.environ.get("REPORT_TO") or "").split(",") if addr.strip()]
    manque = [name for name, value in (
        ("REPORT_SMTP_USER", user), ("REPORT_SMTP_PASSWORD", password), ("REPORT_TO", to)) if not value]
    return user, password, to, manque


def construire(maintenant=None, db=None):
    fin = (maintenant or datetime.now()).astimezone()
    debut = fin - timedelta(days=INTERVALLE_JOURS)
    db = db if db is not None else load_db()
    weekly = db.get("weekly_report") if isinstance(db.get("weekly_report"), dict) else {}
    chiffres = calculer(lire_evenements(debut, fin), db, weekly.get("niveaux"))
    sujet, texte, corps = rediger(chiffres, debut, fin)
    return chiffres, sujet, texte, corps


def envoyer(sujet, texte, corps, timeout=30):
    user, password, to, manque = config_smtp()
    if manque:
        raise RuntimeError("Variables manquantes dans .env : " + ", ".join(manque))
    message = EmailMessage()
    message["Subject"] = sujet
    message["From"] = user
    message["To"] = ", ".join(to)
    message.set_content(texte)
    message.add_alternative(corps, subtype="html")
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=timeout) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(user, password)
        smtp.send_message(message)


def envoyer_maintenant():
    """Construit et envoie le rapport. Renvoie (ok, message). Ne lève jamais."""
    try:
        chiffres, sujet, texte, corps = construire()
        envoyer(sujet, texte, corps)
    except Exception as exc:  # noqa: BLE001 - réseau, identifiants, disque : on journalise
        _log_line("échec : {}".format(exc))
        return False, str(exc)

    def mutate(db):
        weekly = db.get("weekly_report") if isinstance(db.get("weekly_report"), dict) else {}
        weekly["last_sent"] = datetime.now().astimezone().isoformat(timespec="seconds")
        weekly["niveaux"] = chiffres["niveaux"]
        db["weekly_report"] = weekly

    try:
        update_db(mutate)
    except Exception as exc:  # noqa: BLE001
        _log_line("envoyé, mais date non enregistrée : {}".format(exc))
    _log_line("envoyé à {}".format(len(config_smtp()[2])) + " destinataire(s)")
    return True, "Rapport envoyé."


def est_du(db, maintenant=None):
    weekly = db.get("weekly_report") if isinstance(db.get("weekly_report"), dict) else {}
    last = weekly.get("last_sent")
    if not last:
        return True
    try:
        stamp = datetime.fromisoformat(str(last))
    except ValueError:
        return True
    if stamp.tzinfo is None:
        stamp = stamp.astimezone()
    now = (maintenant or datetime.now()).astimezone()
    return now - stamp >= timedelta(days=INTERVALLE_JOURS)


_demarre = threading.Lock()


def envoyer_si_du_en_arriere_plan():
    """Au démarrage de l'app : envoie si le dernier envoi date de plus de 7 jours.
    Dans un thread, pour ne pas retarder le lancement. En cas d'échec, on réessaiera
    au prochain démarrage."""
    if not _demarre.acquire(blocking=False):
        return None

    def worker():
        try:
            if not est_du(load_db()):
                return
            if config_smtp()[3]:
                _log_line("rapport dû mais .env incomplet : " + ", ".join(config_smtp()[3]))
                return
            envoyer_maintenant()
        except Exception as exc:  # noqa: BLE001
            _log_line("échec au démarrage : {}".format(exc))

    thread = threading.Thread(target=worker, name="rapport-hebdo", daemon=True)
    thread.start()
    return thread
