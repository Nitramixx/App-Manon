"""Réglages de l'aide vocale, du journal et de l'exercice Mots.

Les seuils et les identifiants vivent ici pour pouvoir être changés
sans ouvrir la logique des exercices.
"""

import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

LOG_RETENTION_DAYS = 180
LOG_MAX_EVENTS = 200
LOG_MAX_BYTES = 64 * 1024
LOG_TARGET_MAX_LEN = 120

PALIER_ORDER = ("1a", "1b", "2a", "2b", "2c", "3a")

# Compter : un nombre cible à la fois, de 1 jusqu'à 5.
# Deux réussites font passer à l'étape suivante. Deux aides de suite
# sur l'épreuve sans indice ramènent à « donne-moi » avec les emplacements.
COMPTER_MAX = 5
COMPTER_SESSION = 4
COMPTER_ADVANCE = 2
COMPTER_HELP_BACK = 2
PROGRESS_WINDOW = 10
PROGRESS_PROMOTE_MIN = 8
PROGRESS_DEMOTE_MAX = 4
PROGRESS_HELP_STREAK = 3
RECENT_WORDS = 20

DEFAULT_VOICE_SLUG = "defaut"
DEFAULT_VOICE_ID = "voice_592"  # Marie (français) — Voxtral 3
TTS_MODEL = "voxtral-mini-tts-3-0"
CHAT_MODEL = "mistral-small-latest"  # propose la phrase d'un nouveau mot (article + accents)
VOICE_RETENTION_DAYS = 365

# Lettres et mots courts : Voxtral déraille sur un son isolé (« a », « i ») mais pas dans une phrase.
#   "phrase" : on garde la phrase entière (« C'est un A. »), sans découpe.
#   "coupe"  : on fait dire LETTER_CARRIERS / WORD_CARRIERS et on ne garde que le dernier mot.
#   "direct" : l'ancienne méthode (la lettre seule).
# Changer de mode puis « Régénérer seulement ce qui a changé » refait les sons concernés.
CARRIER_MODE = "phrase"  # mots courts et longs

# Lettres : voix générique (plus stable sur les sons courts que la voix clonée), lettre seule.
# LETTER_VOICE_ID = None pour reprendre la voix clonée ; LETTER_MODE = "phrase" ou "coupe"
# pour revenir aux phrases porteuses (« Il faut un bé. » / « C'est un B. »).
LETTER_VOICE_ID = DEFAULT_VOICE_ID  # Marie (Voxtral)
LETTER_MODE = "phrase"  # « Il faut un bé. » ; "direct" = lettre seule (mal prononcée, 2026-12-06)
LETTER_SENTENCE_MAX_SECONDS = 2.8  # « Il faut un bé. » ≈ 2 s ; au-delà, le modèle a dérapé
# Lettre touchée par Manon (mode phrase) : jamais de voix sur une erreur ni en dictée.
# Niveaux « recopier » (mot affiché, pas de dictée) : True = après une BONNE lettre, on la dit
# (TAP_SENTENCES, « C'est un B. »), et la dernière lettre finit avant le mot et le bravo.
COPY_LETTER_SOUND = True
# Lettre demandée (consigne) : {say} = lettre écrite comme elle se dit (« bé »), {letter} = « B ».
LETTER_SENTENCES = ("Il faut un {say}.", "La lettre suivante est un {letter}.")
# Lettre touchée par Manon (retour) : jamais « Il faut », sinon une mauvaise lettre serait annoncée comme la bonne.
TAP_SENTENCES = ("C'est un {letter}.", "C'est la lettre {letter}.")
# Mots : phrase de data/mots_phrases.json (avec les accents), sinon celle-ci.
WORD_SENTENCES = ("Le mot est {}.",)

# Mode "coupe" : Voxtral déraille sur un son isolé (« a », « i ») mais pas dans une phrase.
# On fait dire la phrase, puis on ne garde que le dernier mot, après la pause.
# Le « : » ou le « … » force cette pause : sans elle, « un A » se lie (« un-nA »)
# et la coupe garderait le « n ». Les modèles sont essayés dans l'ordre.
LETTER_CARRIERS = ("Voici la lettre : {}.", "Écoute bien… {}.")
WORD_CARRIERS = ("Voici le mot : {}.", "Écoute bien… {}.")
CARRIER_WORD_MAX_LETTERS = 4  # « chat », « lune » : oui ; « soleil » : non
ADMIN_SESSION_MINUTES = 15
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"

VOICE_SAMPLE_SCRIPT = (
    "Bonjour Manon. Je m'appelle Martin. "
    "Aujourd'hui on lit les lettres A, B, C, D, E, F, G. "
    "Puis H, I, J, K, L, M, N, O, P. "
    "Et aussi Q, R, S, T, U, V, W, X, Y, Z. "
    "On dit CHAT, PAPA, MAMAN, LUNE, VELO, BALLE, POMME, SOLEIL. "
    "Bravo Manon, tu écoutes bien. Super !"
)


def voice_data_dir():
    return os.path.join(BASE_DIR, "voice_data")


def voice_samples_dir():
    return os.path.join(voice_data_dir(), "samples")


def voices_audio_dir():
    return os.path.join(BASE_DIR, "static", "audio", "voices")

# dictate : none (mot visible), letter (lettre à l'oreille), word (mot entier).
# mode word_letters : les tuiles sont les lettres du mot.
# mode choice : un petit choix pour la lettre en cours.
PALIERS = {
    "1a": {
        "niveau": 1,
        "show_model": True,
        "highlight_expected": True,
        "dictate": "none",
        "mode": "word_letters",
        "intruders": 0,
    },
    "1b": {
        "niveau": 1,
        "show_model": True,
        "highlight_expected": False,
        "dictate": "none",
        "mode": "word_letters",
        "intruders": 2,
    },
    "2a": {
        "niveau": 2,
        "show_model": True,
        "highlight_expected": False,
        "dictate": "letter",
        "mode": "choice",
        "choices": 2,
    },
    "2b": {
        "niveau": 2,
        "show_model": True,
        "highlight_expected": False,
        "dictate": "letter",
        "mode": "choice",
        "choices": 3,
    },
    "2c": {
        "niveau": 2,
        "show_model": False,
        "highlight_expected": False,
        "dictate": "letter",
        "mode": "choice",
        "choices": 4,
    },
    "3a": {
        "niveau": 3,
        "show_model": False,
        "highlight_expected": False,
        "dictate": "word",
        "mode": "choice",
        "choices_min": 4,
        "choices_max": 6,
    },
}


def logs_clicks_dir():
    override = os.environ.get("MANON_LOGS_DIR")
    if override:
        return override
    return os.path.join(BASE_DIR, "logs", "clicks")


def database_path():
    override = os.environ.get("MANON_DATABASE")
    if override:
        return override
    return os.path.join(BASE_DIR, "database.json")


def data_path(name):
    return os.path.join(BASE_DIR, "data", name)
