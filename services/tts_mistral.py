"""Appels Mistral TTS / clonage de voix. Aucune clé n'est renvoyée au navigateur."""

from __future__ import annotations

import array
import base64
import io
import json
import math
import os
import re
import sys
import threading
import time
import wave
from datetime import datetime, timedelta, timezone

from config_ia import (
    ALPHABET,
    CHAT_MODEL,
    CARRIER_MODE,
    CARRIER_WORD_MAX_LETTERS,
    DEFAULT_VOICE_ID,
    DEFAULT_VOICE_SLUG,
    LETTER_CARRIERS,
    LETTER_MODE,
    LETTER_SENTENCE_MAX_SECONDS,
    COPY_LETTER_SOUND,
    LETTER_SENTENCES,
    LETTER_VOICE_ID,
    TAP_SENTENCES,
    TTS_MODEL,
    VOICE_RETENTION_DAYS,
    voice_samples_dir,
    voices_audio_dir,
    WORD_CARRIERS,
    WORD_SENTENCES,
)
from services.catalog import letter_specs, phrases, word_phrases, word_slug, words_for
from services.compter import compter_phrases
from services.storage import load_db, update_db

_gen_lock = threading.Lock()
_jobs = {}
_jobs_lock = threading.Lock()


def _slugify(name):
    text = (name or "").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text, flags=re.IGNORECASE)
    text = text.strip("-") or "voix"
    return text[:40]


def _client(api_key=None):
    key = api_key or os.environ.get("MISTRAL_API_KEY", "").strip()
    if not key:
        raise RuntimeError("MISTRAL_API_KEY manquante. Renseigne-la dans le fichier .env.")
    try:
        from mistralai.client import Mistral
    except ImportError as exc:
        raise RuntimeError("Le module mistralai n'est pas installé.") from exc
    return Mistral(api_key=key)


def mistral_configured():
    return bool(os.environ.get("MISTRAL_API_KEY", "").strip())


def _short_mode():
    """Méthode et modèles de phrase pour les mots (CARRIER_MODE)."""
    if CARRIER_MODE == "phrase":
        return "sentence", LETTER_SENTENCES, WORD_SENTENCES
    if CARRIER_MODE == "coupe":
        return "carrier", LETTER_CARRIERS, WORD_CARRIERS
    return "direct", (), ()


def _letter_mode():
    """Méthode et modèles de phrase pour les lettres (LETTER_MODE)."""
    if LETTER_MODE == "phrase":
        return "sentence", LETTER_SENTENCES
    if LETTER_MODE == "coupe":
        return "carrier", LETTER_CARRIERS
    return "direct", ()


def _letters_only(text):
    import unicodedata

    plain = unicodedata.normalize("NFKD", str(text or ""))
    plain = "".join(char for char in plain if not unicodedata.combining(char))
    return re.sub(r"[^A-Z]", "", plain.upper())


def suggest_word_phrase(word, client=None):
    """Phrase courte pour un nouveau mot (« ARAIGNEE » → « C'est une araignée. »). None si douteuse."""
    client = client or _client()
    prompt = (
        "Jeu d'écriture pour une enfant. Le mot est écrit en majuscules, sans accents : « {} ». "
        "Écris UNE phrase très courte, lue à voix haute pour présenter ce mot, de la forme "
        "« C'est un … », « C'est une … », « C'est le … », « C'est la … » ou « Ce sont des … ». "
        "Écris le mot correctement, avec ses accents. Réponds uniquement par la phrase."
    ).format(word)
    response = client.chat.complete(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
    )
    text = str(response.choices[0].message.content or "").strip()
    text = text.splitlines()[0].strip().strip("\"«» ") if text else ""
    if not text or len(text) > 60 or _letters_only(word) not in _letters_only(text):
        return None
    if text[-1] not in ".!?":
        text += "."
    return text


def list_generation_items(db=None):
    db = db if db is not None else load_db()
    items = []
    short_method, _, word_templates = _short_mode()
    letter_method, letter_templates = _letter_mode()
    sentence_mode = short_method == "sentence"
    letter_sentences = letter_method == "sentence"
    specs = letter_specs()
    spoken_words = word_phrases() if sentence_mode else {}

    def letter_lines(templates, letter, spec):
        return [template.format(letter, say=spec["text"], letter=letter) for template in templates]

    for letter in ALPHABET:
        spec = specs.get(letter) or {"text": letter, "phonemes": None}
        items.append({
            "id": "lettres/" + letter,
            "kind": "lettre",
            "label": letter,
            "text": spec["text"],
            "phonemes": spec.get("phonemes"),
            "file": "lettres/{}.wav".format(letter),
            "method": letter_method,
            "carriers": (
                ([spec["phrase"]] if spec.get("phrase") and letter_sentences else [])
                + letter_lines(letter_templates, letter, spec)
            ),
        })
    if letter_sentences and COPY_LETTER_SOUND:
        for letter in ALPHABET:
            spec = specs.get(letter) or {"text": letter, "phonemes": None}
            items.append({
                "id": "touches/" + letter,
                "kind": "touche",
                "label": letter,
                "text": spec["text"],
                "phonemes": spec.get("phonemes"),
                "file": "touches/{}.wav".format(letter),
                "method": "sentence",
                "carriers": letter_lines(TAP_SENTENCES, letter, spec),
            })
    for word in words_for(db, "Tout"):
        mot = word["mot"]
        # Mode phrase : tous les mots (« dragon » à l'anglaise, « araignee » sans accent).
        short = bool(word_templates) and (sentence_mode or _letter_count(mot) <= CARRIER_WORD_MAX_LETTERS)
        own = word.get("phrase") or spoken_words.get(word_slug(mot))
        items.append({
            "id": "mots/" + word_slug(mot),
            "kind": "mot",
            "label": mot,
            "text": mot.lower(),
            "file": "mots/{}.wav".format(word_slug(mot)),
            "method": short_method if short else "direct",
            "carriers": (
                ([own] if own else []) + [template.format(mot.lower()) for template in word_templates]
            ) if short else [],
        })
    from services.personnes import prenoms_distincts, voix_fichier, voix_id
    for prenom in prenoms_distincts(db):
        items.append({
            "id": voix_id(prenom),
            "kind": "prenom",
            "label": prenom,
            "text": prenom,
            "file": voix_fichier(prenom),
            "method": "direct",
            "carriers": [],
        })
    for phrase in phrases():
        items.append({
            "id": "phrases/" + phrase["id"],
            "kind": "phrase",
            "label": phrase["id"],
            "text": phrase["text"],
            "file": "phrases/{}.wav".format(phrase["id"]),
            "method": "direct",
            "carriers": [],
        })
    for key, text in compter_phrases():
        items.append({
            "id": "compter/" + key,
            "kind": "phrase",
            "label": text,
            "text": text,
            "file": "compter/{}.wav".format(key),
            "method": "direct",
            "carriers": [],
        })
    from services.courrier import phrases_a_generer
    for item_id, text in phrases_a_generer(db):
        items.append({
            "id": item_id,
            "kind": "phrase",
            "label": text,
            "text": text,
            "file": item_id + ".wav",
            "method": "direct",
            "carriers": [],
        })
    return items


def _manifest_path(slug):
    return os.path.join(voices_audio_dir(), slug, "manifest.json")


def read_manifest(slug):
    path = _manifest_path(slug)
    if not os.path.isfile(path):
        return {"slug": slug, "items": {}, "updated_at": None}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {"slug": slug, "items": {}, "updated_at": None}
    if not isinstance(data, dict):
        return {"slug": slug, "items": {}, "updated_at": None}
    data.setdefault("items", {})
    return data


def write_manifest(slug, manifest):
    folder = os.path.join(voices_audio_dir(), slug)
    os.makedirs(folder, exist_ok=True)
    manifest = dict(manifest)
    manifest["slug"] = slug
    manifest["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    path = _manifest_path(slug)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, path)
    return manifest


def spoken_line(item):
    """La phrase à lire au micro : celle que Manon entendra."""
    carriers = item.get("carriers") or []
    if item.get("method") == "sentence" and carriers:
        return str(carriers[0])
    return str(item.get("text") or "")


def should_generate(item, current, only_missing, voice_id):
    """Une prise au micro n'est jamais écrasée par la génération."""
    current = current or {}
    if current.get("source") == "manuel" and current.get("status") == "ok":
        return False
    if only_missing and current.get("status") == "ok":
        same_text = current.get("text") == item.get("text")
        same_phones = current.get("phonemes") == item.get("phonemes")
        same_method = (current.get("method") or "direct") == item.get("method", "direct")
        stale_sentence = (
            item.get("method") == "sentence"
            and not current.get("carrier_custom")
            and current.get("carrier_text") not in (item.get("carriers") or [])
        )
        same_voice = current.get("voice_id") == voice_id
        if same_text and same_phones and same_method and same_voice and not stale_sentence:
            return False
    return True


def save_manual_take(slug, item_id, audio, db=None):
    """Range un WAV enregistré à la place de la synthèse, pour cette voix."""
    if not isinstance(audio, (bytes, bytearray)) or len(audio) < 44:
        raise ValueError("Le fichier n'est pas un WAV.")
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise ValueError("Le fichier n'est pas un WAV.")
    if len(audio) > 2 * 1024 * 1024:
        raise ValueError("Enregistrement trop lourd.")
    if ".." in str(slug) or not str(slug).replace("-", "").replace("_", "").isalnum():
        raise ValueError("Voix inconnue.")
    db = db if db is not None else load_db()
    items = {item["id"]: item for item in list_generation_items(db)}
    item = items.get(item_id)
    if not item or ".." in str(item.get("file") or ""):
        raise KeyError(item_id)
    try:
        duration = wav_duration(audio)
    except (wave.Error, EOFError) as exc:
        raise ValueError("WAV illisible.") from exc
    if duration < 0.15 or duration > 12:
        raise ValueError("L'enregistrement doit durer entre 0,2 et 12 secondes.")
    dest = os.path.join(voices_audio_dir(), slug, item["file"])
    _save_audio(dest, audio)
    prompt = spoken_line(item)
    manifest = read_manifest(slug)
    manifest.setdefault("items", {})[item_id] = {
        "status": "ok",
        "text": item.get("text"),
        "phonemes": item.get("phonemes"),
        "method": item.get("method") or "direct",
        "carrier_text": prompt if prompt != item.get("text") else None,
        "carrier_custom": True,
        "source": "manuel",
        "file": item["file"],
        "bytes": len(audio),
        "duration": round(duration, 2),
        "model": "manuel",
        "voice_id": "manuel",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    write_manifest(slug, manifest)
    return manifest["items"][item_id]


RECORD_GROUPS = (
    ("compter", "Comptage"),
    ("phrases", "Phrases"),
    ("lettres", "Lettres"),
    ("touches", "Lettres touchées"),
    ("mots", "Mots"),
)


def recording_lines(slug, db=None):
    """Phrases à lire, groupées, avec l'état de la prise manuelle."""
    db = db if db is not None else load_db()
    stored = (read_manifest(slug).get("items") or {})
    grouped = {key: [] for key, _label in RECORD_GROUPS}
    for item in list_generation_items(db):
        group = str(item.get("id") or "").split("/", 1)[0]
        if group not in grouped:
            continue
        entry = stored.get(item["id"]) or {}
        full = os.path.join(voices_audio_dir(), slug, item["file"])
        present = entry.get("status") == "ok" and os.path.isfile(full)
        manual = present and entry.get("source") == "manuel"
        grouped[group].append({
            "id": item["id"],
            "prompt": spoken_line(item),
            "label": item.get("label") or "",
            "done": manual,
            "manual": manual,
            "url": "/static/audio/voices/{}/{}".format(slug, item["file"]) if present else "",
        })
    sections = []
    for key, label in RECORD_GROUPS:
        lines = grouped[key]
        if not lines:
            continue
        sections.append({
            "id": key,
            "label": label,
            "lines": lines,
            "done": sum(1 for line in lines if line["done"]),
            "total": len(lines),
        })
    return sections


def progress_for(slug, db=None):
    items = list_generation_items(db)
    manifest = read_manifest(slug)
    stored = manifest.get("items") or {}
    ok = sum(1 for item in items if (stored.get(item["id"]) or {}).get("status") == "ok")
    fail = sum(1 for item in items if (stored.get(item["id"]) or {}).get("status") == "error")
    by_kind = {}
    for item in items:
        kind = item["kind"]
        bucket = by_kind.setdefault(kind, {"ok": 0, "total": 0})
        bucket["total"] += 1
        if (stored.get(item["id"]) or {}).get("status") == "ok":
            bucket["ok"] += 1
    job = get_job(slug)
    return {
        "total": len(items),
        "ok": ok,
        "fail": fail,
        "by_kind": by_kind,
        "running": bool(job and job.get("running")),
        "job": job,
    }


def get_job(slug):
    with _jobs_lock:
        return dict(_jobs.get(slug) or {})


def _set_job(slug, **fields):
    with _jobs_lock:
        current = _jobs.setdefault(slug, {"running": False, "done": 0, "total": 0, "error": ""})
        current.update(fields)
        return dict(current)


def wav_duration(audio):
    with wave.open(io.BytesIO(audio), "rb") as handle:
        rate = handle.getframerate() or 1
        return handle.getnframes() / float(rate)


def _letter_count(text):
    return len([char for char in str(text) if char.isalpha()])


MIN_CUT_SECONDS = 0.15


def isolate_last_word(audio, min_gap=0.12, frame=0.01, rel_threshold=0.08, pad=0.03, tail=0.08):
    """Garde ce qui suit la pause de la phrase porteuse (« Voici la lettre : A. »).

    La pause retenue est la plus longue, pas la dernière : « igrec » peut contenir
    sa propre petite pause entre « i » et « grec ». Les occlusions (« k », « g »)
    font moins de `min_gap` et ne comptent pas. Renvoie (wav, infos) ou None
    s'il n'y a pas de pause nette.
    """
    with wave.open(io.BytesIO(audio), "rb") as handle:
        params = handle.getparams()
        frames = handle.readframes(handle.getnframes())
    if params.sampwidth != 2 or not frames:
        return None
    samples = array.array("h")
    samples.frombytes(frames[: len(frames) - len(frames) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    channels = params.nchannels or 1
    if channels > 1:
        samples = array.array("h", samples[::channels])
    rate = params.framerate or 1
    step = max(1, int(rate * frame))
    energies = []
    for start in range(0, len(samples), step):
        chunk = samples[start:start + step]
        energies.append(math.sqrt(sum(value * value for value in chunk) / len(chunk)))
    peak = max(energies) if energies else 0
    if peak <= 0:
        return None
    voiced = [energy > peak * rel_threshold for energy in energies]

    def runs(flags):
        result = []
        for index, flag in enumerate(flags):
            if result and result[-1][0] == flag:
                result[-1][2] = index + 1
            else:
                result.append([flag, index, index + 1])
        return result

    # Clics ou souffles de moins de 30 ms : pas de la parole.
    for flag, start, end in runs(voiced):
        if flag and end - start < 3:
            for index in range(start, end):
                voiced[index] = False
    segments = runs(voiced)
    voiced_runs = [seg for seg in segments if seg[0]]
    if len(voiced_runs) < 2:
        return None
    last_end = voiced_runs[-1][2]
    min_frames = int(round(min_gap / frame))
    gap = None
    for flag, start, end in segments:
        if not flag and end - start >= min_frames and start > voiced_runs[0][1] and end < last_end:
            if gap is None or end - start >= gap[1] - gap[0]:
                gap = (start, end)
    if gap is None:
        return None
    first = max(gap[0], gap[1] - int(round(pad / frame))) * step
    last = min(len(samples), last_end * step + int(rate * tail))
    word = array.array("h", samples[first:last])
    fade_in = min(len(word), int(rate * 0.01))
    fade_out = min(len(word), int(rate * 0.03))
    for index in range(fade_in):
        word[index] = int(word[index] * index / fade_in)
    for index in range(fade_out):
        position = len(word) - 1 - index
        word[position] = int(word[position] * index / fade_out)
    if sys.byteorder == "big":
        word.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(word.tobytes())
    return out.getvalue(), {
        "pause": round((gap[1] - gap[0]) * frame, 2),
        "source_duration": round(len(samples) / float(rate), 2),
    }


def duration_limit(kind, text):
    """Au-delà, Voxtral a presque toujours continué à parler tout seul."""
    count = len([char for char in str(text) if char.isalpha()])
    if kind in ("lettre", "touche"):
        # « i » ou « ka » doit tenir en une seconde et demie. « igrec » a plus de marge.
        return 1.6 if count <= 3 else 2.5
    if kind == "phrase":
        return max(3.5, min(6.0, 0.35 * count + 1.2))
    return max(2.5, min(5.0, 0.4 * count + 0.8))


def _hint_word(text):
    raw = str(text).strip().split()[0] if str(text).strip() else ""
    return raw.strip(".,!?;:…\"'«»")


def _hints_for(text, phonemes):
    # Sur « ka », « i » ou « euh », les phonèmes font dérailler le modèle
    # (parfois plus d'une minute de parole inventée). Le texte est déjà phonétique.
    if not phonemes:
        return None
    word = _hint_word(text)
    if len(word) < 4:
        return None
    return {word: list(phonemes)}


def _speech_plans(text, phonemes, max_seconds):
    hints = _hints_for(text, phonemes)
    plans = [{"text": text, "hints": hints, "expressiveness": None}]
    if max_seconds is None:
        return plans
    closed = str(text).rstrip()
    if closed and closed[-1] not in ".!?…":
        closed += "."
    plans.append({"text": closed, "hints": None, "expressiveness": 1.0})
    return plans


def _request_audio(client, spoken, voice_id, hints, expressiveness):
    last_error = None
    for attempt in range(3):
        try:
            kwargs = {
                "model": TTS_MODEL,
                "input": spoken,
                "voice_id": voice_id,
                "response_format": "wav",
            }
            if hints:
                kwargs["phoneme_hints"] = hints
            if expressiveness is not None:
                kwargs["expressiveness"] = expressiveness
            response = client.audio.speech.complete(**kwargs)
            audio_b64 = getattr(response, "audio_data", None)
            if not audio_b64:
                raise RuntimeError("Réponse TTS sans audio_data.")
            return base64.b64decode(audio_b64)
        except Exception as exc:  # noqa: BLE001 - on réessaie les erreurs réseau/API
            last_error = exc
            message = str(exc)
            if hints and ("422" in message or "phoneme" in message.lower()) and attempt == 0:
                hints = None
                continue
            retryable = any(token in message for token in ("429", "500", "502", "503", "504"))
            if not retryable or attempt == 2:
                break
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(str(last_error) if last_error else "Échec TTS")


def _save_audio(dest_path, audio):
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    with open(dest_path, "wb") as handle:
        handle.write(audio)


def _try_carriers(client, carriers, voice_id, max_seconds, keep_sentence=False, sentence_limit=None):
    """Phrase porteuse, gardée entière ou découpée au dernier mot.

    Renvoie {"audio": ...} ou {"errors": [...]} si aucune phrase ne convient.
    """
    errors = []
    for sentence in carriers or []:
        try:
            raw = _request_audio(client, sentence, voice_id, None, None)
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))
            continue
        if keep_sentence:
            duration = wav_duration(raw)
            limit = sentence_limit or duration_limit("phrase", sentence)
            if duration > limit:
                errors.append("phrase trop longue ({:.1f} s) pour « {} »".format(duration, sentence))
                continue
            return {"audio": raw, "duration": duration, "sentence": sentence,
                    "info": {"pause": None, "source_duration": round(duration, 2)}, "errors": errors}
        try:
            cut = isolate_last_word(raw)
        except (wave.Error, EOFError, ValueError):
            cut = None
        if cut is None:
            errors.append("pas de pause nette dans « {} »".format(sentence))
            continue
        audio, info = cut
        duration = wav_duration(audio)
        if duration < MIN_CUT_SECONDS:
            errors.append("coupe trop courte ({:.2f} s) dans « {} »".format(duration, sentence))
            continue
        if max_seconds is not None and duration > max_seconds:
            errors.append("coupe trop longue ({:.1f} s) dans « {} »".format(duration, sentence))
            continue
        return {"audio": audio, "duration": duration, "sentence": sentence, "info": info, "errors": errors}
    return {"errors": errors}


def synthesize(text, voice_id, dest_path, client=None, phonemes=None, max_seconds=None,
               carriers=None, keep_sentence=False, sentence_limit=None):
    client = client or _client()
    carrier_errors = []
    if carriers:
        found = _try_carriers(client, carriers, voice_id, max_seconds, keep_sentence, sentence_limit)
        if found.get("audio"):
            _save_audio(dest_path, found["audio"])
            return {
                "status": "ok",
                "text": text,
                "phonemes": list(phonemes) if phonemes else None,
                "hints_used": False,
                "method": "sentence" if keep_sentence else "carrier",
                "carrier_text": found["sentence"],
                "carrier_pause": found["info"]["pause"],
                "carrier_source_duration": found["info"]["source_duration"],
                "carrier_errors": (found.get("errors") or [])[:4] or None,
                "model": TTS_MODEL,
                "voice_id": voice_id,
                "bytes": len(found["audio"]),
                "duration": round(found["duration"], 2),
                "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            }
        carrier_errors = found.get("errors") or []
    best = None
    last_error = None
    for plan in _speech_plans(text, phonemes, max_seconds):
        try:
            audio = _request_audio(
                client,
                plan["text"],
                voice_id,
                plan["hints"],
                plan["expressiveness"],
            )
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            continue
        duration = wav_duration(audio)
        if best is None or duration < best["duration"]:
            best = {"audio": audio, "duration": duration, "hints": plan["hints"]}
        if max_seconds is None or duration <= max_seconds:
            break
    if best is None:
        raise RuntimeError(str(last_error) if last_error else "Échec TTS")
    if max_seconds is not None and best["duration"] > max_seconds:
        raise RuntimeError(
            "Audio trop long ({:.1f} s) pour « {} ».".format(best["duration"], text)
        )
    audio = best["audio"]
    _save_audio(dest_path, audio)
    return {
        "status": "ok",
        "text": text,
        "phonemes": list(phonemes) if phonemes else None,
        "hints_used": bool(best["hints"]),
        # « carrier » demandé mais repli sur l'ancienne méthode : gardé pour le relancer plus tard.
        "method": "direct-fallback" if carriers else "direct",
        "carrier_errors": carrier_errors[:4] if carriers else None,
        "model": TTS_MODEL,
        "voice_id": voice_id,
        "bytes": len(audio),
        "duration": round(best["duration"], 2),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }


def create_cloned_voice(name, sample_bytes, sample_filename="sample.wav", client=None):
    client = client or _client()
    sample_b64 = base64.b64encode(sample_bytes).decode("ascii")
    voice = client.audio.voices.create(
        name=name,
        sample_audio=sample_b64,
        sample_filename=sample_filename,
        languages=["fr"],
        retention_notice=VOICE_RETENTION_DAYS,
    )
    voice_id = getattr(voice, "id", None)
    if not voice_id:
        raise RuntimeError("Mistral n'a pas renvoyé de voice_id.")
    created = getattr(voice, "created_at", None) or datetime.now(timezone.utc)
    if isinstance(created, str):
        created_at = created
        expires_at = None
    else:
        created_at = created.astimezone().isoformat(timespec="seconds")
        expires_at = (created + timedelta(days=VOICE_RETENTION_DAYS)).astimezone().isoformat(timespec="seconds")
    return {
        "voice_id": voice_id,
        "created_at": created_at,
        "expires_at": expires_at,
        "retention_notice": VOICE_RETENTION_DAYS,
    }


def save_sample(slug, sample_bytes, filename="sample.wav"):
    folder = voice_samples_dir()
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(filename)[1].lower() or ".wav"
    if ext not in (".wav", ".mp3"):
        ext = ".wav"
    path = os.path.join(folder, slug + ext)
    with open(path, "wb") as handle:
        handle.write(sample_bytes)
    return path


def ensure_unique_slug(name, existing):
    base = _slugify(name)
    slug = base
    index = 2
    while slug in existing or slug == DEFAULT_VOICE_SLUG:
        slug = "{}-{}".format(base, index)
        index += 1
    return slug


def register_voice_meta(meta):
    def mutate(db):
        voices = db.setdefault("voices", [])
        voices[:] = [item for item in voices if item.get("slug") != meta["slug"]]
        voices.append(meta)
        settings = db.setdefault("voice_settings", {})
        if not settings.get("active"):
            settings["active"] = meta["slug"]

    return update_db(mutate)


def set_active_voice(slug):
    def mutate(db):
        settings = db.setdefault("voice_settings", {})
        settings["active"] = slug

    update_db(mutate)


def delete_voice(slug):
    import shutil

    def mutate(db):
        db["voices"] = [item for item in db.get("voices", []) if item.get("slug") != slug]
        settings = db.setdefault("voice_settings", {})
        if settings.get("active") == slug:
            settings["active"] = DEFAULT_VOICE_SLUG if slug != DEFAULT_VOICE_SLUG else ""

    update_db(mutate)
    audio_dir = os.path.join(voices_audio_dir(), slug)
    if os.path.isdir(audio_dir):
        shutil.rmtree(audio_dir, ignore_errors=True)
    samples = voice_samples_dir()
    for name in os.listdir(samples) if os.path.isdir(samples) else []:
        if name.startswith(slug + "."):
            try:
                os.remove(os.path.join(samples, name))
            except OSError:
                pass


def _voice_id_for(slug, db=None):
    db = db if db is not None else load_db()
    if slug == DEFAULT_VOICE_SLUG:
        return DEFAULT_VOICE_ID
    for item in db.get("voices") or []:
        if item.get("slug") == slug:
            return item.get("voice_id")
    return None


def _voice_for_item(slug, item, db=None):
    """Lettres : voix générique si LETTER_VOICE_ID ; le reste : la voix clonée."""
    if item.get("kind") in ("lettre", "touche") and LETTER_VOICE_ID:
        return LETTER_VOICE_ID
    return _voice_id_for(slug, db)


def generate_item(slug, item_id, text=None, client=None, db=None):
    db = db if db is not None else load_db()
    items = {item["id"]: item for item in list_generation_items(db)}
    item = items.get(item_id)
    if not item:
        raise RuntimeError("Élément inconnu: " + item_id)
    spoken = text if text is not None else item["text"]
    voice_id = _voice_for_item(slug, item, db)
    if not voice_id:
        raise RuntimeError("Aucun voice_id pour " + slug)
    dest = os.path.join(voices_audio_dir(), slug, item["file"])
    phonemes = item.get("phonemes") if spoken == item.get("text") else None
    # Pour une lettre, garder les phonèmes même si le texte admin a un peu dérivé.
    if item.get("kind") == "lettre" and item.get("phonemes") and phonemes is None:
        if spoken.strip().lower() == str(item.get("text") or "").strip().lower():
            phonemes = item.get("phonemes")
    # Texte modifié à la main dans l'admin : on lit ce texte-là, sans phrase porteuse.
    carriers = item.get("carriers") if spoken == item.get("text") else None
    keep_sentence = item.get("method") == "sentence"
    # Mode phrase : une phrase tapée dans l'admin (« C'est un té. ») remplace la phrase porteuse.
    custom = False
    if keep_sentence and spoken != item.get("text") and " " in spoken.strip():
        carriers = [spoken.strip()]
        spoken = item["text"]
        phonemes = None
        custom = True
    meta = synthesize(
        spoken,
        voice_id,
        dest,
        client=client,
        phonemes=phonemes,
        max_seconds=duration_limit(item.get("kind"), spoken),
        carriers=carriers,
        keep_sentence=keep_sentence,
        sentence_limit=LETTER_SENTENCE_MAX_SECONDS if item.get("kind") in ("lettre", "touche") else None,
    )
    meta["file"] = item["file"]
    if custom:
        meta["carrier_custom"] = True  # phrase tapée dans l'admin : « ce qui a changé » ne l'écrase pas
    manifest = read_manifest(slug)
    manifest.setdefault("items", {})[item_id] = meta
    write_manifest(slug, manifest)
    return meta


def generate_all(slug, only_missing=False):
    current_job = get_job(slug)
    if current_job.get("running"):
        # Mot ajouté pendant une génération : on repassera à la fin.
        _set_job(slug, again=True)
        return get_job(slug)
    db = load_db()
    items = list_generation_items(db)
    manifest = read_manifest(slug)
    stored = manifest.get("items") or {}
    todo = []
    for item in items:
        current = stored.get(item["id"]) or {}
        if should_generate(item, current, only_missing, _voice_for_item(slug, item, db)):
            todo.append(item)
    if not todo:
        _set_job(slug, running=False, done=0, total=0, message="Rien à générer")
        return get_job(slug)
    _set_job(slug, running=True, done=0, total=len(todo), error="", message="Génération…")

    def worker():
        with _gen_lock:
            done = 0
            try:
                client = _client()
                for item in todo:
                    try:
                        generate_item(slug, item["id"], text=item["text"], client=client, db=db)
                    except Exception as exc:  # noqa: BLE001
                        manifest_local = read_manifest(slug)
                        manifest_local.setdefault("items", {})[item["id"]] = {
                            "status": "error",
                            "error": str(exc)[:300],
                            "text": item["text"],
                            "file": item["file"],
                            "model": TTS_MODEL,
                            "voice_id": _voice_for_item(slug, item, db),
                            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                        }
                        write_manifest(slug, manifest_local)
                    done += 1
                    _set_job(slug, done=done, total=len(todo), running=True)
            except Exception as exc:  # noqa: BLE001
                _set_job(slug, error=str(exc)[:300])
            finally:
                again = get_job(slug).get("again")
                _set_job(slug, running=False, again=False, message="Terminé")
        if again:
            generate_all(slug, only_missing=True)

    thread = threading.Thread(target=worker, name="tts-" + slug, daemon=True)
    thread.start()
    return get_job(slug)


def start_default_voice_generation():
    def mutate(db):
        voices = db.setdefault("voices", [])
        if not any(item.get("slug") == DEFAULT_VOICE_SLUG for item in voices):
            voices.append({
                "slug": DEFAULT_VOICE_SLUG,
                "name": "Défaut (Marie)",
                "voice_id": DEFAULT_VOICE_ID,
                "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "expires_at": None,
                "consent": True,
                "kind": "preset",
            })
        settings = db.setdefault("voice_settings", {})
        if not settings.get("active"):
            settings["active"] = DEFAULT_VOICE_SLUG

    update_db(mutate)
    return generate_all(DEFAULT_VOICE_SLUG, only_missing=True)
