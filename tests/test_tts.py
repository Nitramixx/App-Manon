import base64
import io
import wave

from services import tts_mistral


def _wav_b64(seconds, rate=8000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x00" * int(rate * seconds))
    return base64.b64encode(buffer.getvalue()).decode("ascii")


class FakeSpeech:
    def complete(self, **kwargs):
        class Response:
            audio_data = "UklGRiQAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQAAAAA="  # tiny wav-ish b64

        return Response()


class FakeVoices:
    def create(self, **kwargs):
        class Voice:
            id = "voice_test_1"
            created_at = "2026-12-05T12:00:00+00:00"

        return Voice()


class FakeAudio:
    def __init__(self):
        self.speech = FakeSpeech()
        self.voices = FakeVoices()


class FakeClient:
    def __init__(self):
        self.audio = FakeAudio()


def test_synthesize_writes_file(tmp_path, monkeypatch):
    dest = tmp_path / "out.wav"
    meta = tts_mistral.synthesize("bonjour", "voice_592", str(dest), client=FakeClient())
    assert dest.exists()
    assert meta["status"] == "ok"
    assert meta["voice_id"] == "voice_592"


def test_letter_specs_prefer_short_french_names():
    from services.catalog import letter_specs
    specs = letter_specs()
    assert specs["I"]["text"] == "i"
    assert specs["I"]["phonemes"] == ["i"]
    assert specs["S"]["text"] == "ès"
    assert specs["S"]["phonemes"] == ["ɛ", "s"]
    assert specs["E"]["text"] == "euh"
    assert specs["Y"]["text"] == "igrec"


def test_short_letter_does_not_send_phoneme_hints(tmp_path):
    calls = []

    class Speech:
        def complete(self, **kwargs):
            calls.append(kwargs)

            class Response:
                audio_data = _wav_b64(0.4)

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    dest = tmp_path / "k.wav"
    meta = tts_mistral.synthesize(
        "ka",
        "voice_592",
        str(dest),
        client=Client(),
        phonemes=["k", "a"],
        max_seconds=2.5,
    )
    assert "phoneme_hints" not in calls[0]
    assert meta["duration"] == 0.4
    assert meta["hints_used"] is False


def test_runaway_audio_is_retried_and_rejected_if_still_long(tmp_path):
    calls = []

    class Speech:
        def complete(self, **kwargs):
            calls.append(kwargs)
            seconds = 0.5 if kwargs.get("expressiveness") == 1.0 else 30

            class Response:
                audio_data = _wav_b64(seconds)

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    dest = tmp_path / "bonjour.wav"
    meta = tts_mistral.synthesize(
        "bonjour",
        "voice_592",
        str(dest),
        client=Client(),
        phonemes=["b", "ɔ̃", "ʒ", "u", "ʁ"],
        max_seconds=2.5,
    )
    assert calls[0]["phoneme_hints"]["bonjour"] == ["b", "ɔ̃", "ʒ", "u", "ʁ"]
    assert calls[1]["expressiveness"] == 1.0
    assert "phoneme_hints" not in calls[1]
    assert meta["duration"] == 0.5
    assert dest.stat().st_size < 20000


def test_duration_limit_flags_a_minute_long_letter():
    assert tts_mistral.duration_limit("lettre", "ka") == 1.6
    assert tts_mistral.duration_limit("phrase", "Encore un mot !") < 5.8


def test_create_cloned_voice_returns_id():
    info = tts_mistral.create_cloned_voice("Martin", b"1234567890", "sample.wav", client=FakeClient())
    assert info["voice_id"] == "voice_test_1"


def test_list_generation_items_covers_letters_words_phrases():
    items = tts_mistral.list_generation_items({"writing_words": [{"word": "CHAT", "tags": ["NATURE"]}]})
    kinds = {item["kind"] for item in items}
    assert {"lettre", "mot", "phrase"} <= kinds
    assert any(item["id"] == "lettres/A" for item in items)
    assert any(item["id"] == "mots/chat" for item in items)


def _tone_wav(parts, rate=24000):
    """parts = [(secondes, amplitude)] ; amplitude 0 = silence."""
    import math
    import struct
    buffer = io.BytesIO()
    frames = bytearray()
    for seconds, amp in parts:
        for index in range(int(rate * seconds)):
            value = int(amp * math.sin(2 * math.pi * 220 * index / rate))
            frames += struct.pack("<h", value)
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(bytes(frames))
    return buffer.getvalue()


def test_isolate_last_word_keeps_what_follows_the_pause():
    # « Voici la lettre » (avec une micro-pause de mot) , pause, « A », silence final.
    audio = _tone_wav([(0.1, 0), (0.5, 9000), (0.05, 0), (0.4, 9000), (0.3, 0), (0.45, 6000), (0.4, 0)])
    audio_cut, info = tts_mistral.isolate_last_word(audio)
    duration = tts_mistral.wav_duration(audio_cut)
    assert 0.45 <= duration <= 0.65
    assert info["pause"] >= 0.25


def test_isolate_last_word_does_not_split_a_short_closure():
    # Occlusion de 60 ms dans « ka » : ce n'est pas la pause de la phrase porteuse.
    audio = _tone_wav([(0.6, 9000), (0.25, 0), (0.08, 6000), (0.06, 0), (0.3, 6000), (0.2, 0)])
    audio_cut, _ = tts_mistral.isolate_last_word(audio)
    assert tts_mistral.wav_duration(audio_cut) >= 0.44


def test_isolate_last_word_without_pause_returns_none():
    assert tts_mistral.isolate_last_word(_tone_wav([(1.0, 9000), (0.2, 0)])) is None


def test_letter_uses_carrier_sentence_then_cuts(tmp_path):
    calls = []
    sentence_audio = _tone_wav([(0.6, 9000), (0.3, 0), (0.5, 6000), (0.3, 0)])

    class Speech:
        def complete(self, **kwargs):
            calls.append(kwargs)

            class Response:
                audio_data = base64.b64encode(sentence_audio).decode("ascii")

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    dest = tmp_path / "A.wav"
    meta = tts_mistral.synthesize(
        "a", "voice_592", str(dest), client=Client(), phonemes=["a"],
        max_seconds=1.6, carriers=["Voici la lettre : A."],
    )
    assert calls[0]["input"] == "Voici la lettre : A."
    assert meta["method"] == "carrier"
    assert meta["text"] == "a"
    assert 0.5 <= meta["duration"] <= 0.7


def test_carrier_without_pause_falls_back_to_direct(tmp_path):
    calls = []

    class Speech:
        def complete(self, **kwargs):
            calls.append(kwargs)
            audio = _tone_wav([(1.2, 9000)]) if kwargs["input"].startswith("Voici") else _tone_wav([(0.5, 6000)])

            class Response:
                audio_data = base64.b64encode(audio).decode("ascii")

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    meta = tts_mistral.synthesize(
        "a", "voice_592", str(tmp_path / "A.wav"), client=Client(),
        max_seconds=1.6, carriers=["Voici la lettre : A."],
    )
    assert meta["method"] == "direct-fallback"
    assert calls[-1]["input"] == "a"


def test_items_mark_letters_and_short_words_for_carrier():
    items = {item["id"]: item for item in tts_mistral.list_generation_items(
        {"writing_words": [{"word": "CHAT"}, {"word": "SOLEIL"}]}
    )}
    method, _, _ = tts_mistral._short_mode()
    letter_method, letters = tts_mistral._letter_mode()
    assert items["lettres/A"]["method"] == letter_method
    assert items["lettres/A"]["carriers"] == [template.format("A", say="a", letter="A") for template in letters]
    assert items["mots/chat"]["method"] == method
    # Mode phrase : tous les mots ; mode coupe : seulement les mots courts.
    assert items["mots/soleil"]["method"] == ("sentence" if method == "sentence" else "direct")


def test_isolate_last_word_keeps_a_pause_inside_the_word():
    # « Voici la lettre » , pause longue (« : »), « i » , petite pause, « grec ».
    audio = _tone_wav([(0.6, 9000), (0.4, 0), (0.15, 6000), (0.2, 0), (0.35, 6000), (0.3, 0)])
    audio_cut, info = tts_mistral.isolate_last_word(audio)
    assert tts_mistral.wav_duration(audio_cut) >= 0.7
    assert info["pause"] >= 0.35


def test_sentence_mode_keeps_the_whole_sentence(tmp_path):
    sentence_audio = _tone_wav([(0.6, 9000), (0.05, 0), (0.4, 6000), (0.2, 0)])

    class Speech:
        def complete(self, **kwargs):
            class Response:
                audio_data = base64.b64encode(sentence_audio).decode("ascii")

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    meta = tts_mistral.synthesize(
        "a", "voice_592", str(tmp_path / "A.wav"), client=Client(),
        max_seconds=1.6, carriers=["C'est un A."], keep_sentence=True,
    )
    assert meta["method"] == "sentence"
    assert meta["carrier_text"] == "C'est un A."
    assert meta["duration"] == round(tts_mistral.wav_duration(sentence_audio), 2)


def test_default_mode_is_whole_sentence():
    items = {item["id"]: item for item in tts_mistral.list_generation_items({"writing_words": [{"word": "FÉE"}]})}
    # Lettres : « Il faut un … », voix générique ; la lettre touchée ne parle pas.
    assert items["lettres/B"]["method"] == "sentence"
    assert items["lettres/B"]["carriers"] == ["Il faut un bé.", "La lettre suivante est un B."]
    assert items["touches/B"]["kind"] == "touche"
    assert items["mots/fee"]["carriers"][0] == "C'est une fée."
    assert items["mots/fee"]["carriers"][-1] == "Le mot est fée."


def test_admin_sentence_replaces_carrier_in_sentence_mode(tmp_path, monkeypatch):
    calls = []
    sentence_audio = _tone_wav([(0.9, 9000), (0.2, 0)])

    class Speech:
        def complete(self, **kwargs):
            calls.append(kwargs["input"])

            class Response:
                audio_data = base64.b64encode(sentence_audio).decode("ascii")

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    monkeypatch.setattr(tts_mistral, "voices_audio_dir", lambda: str(tmp_path))
    monkeypatch.setattr(tts_mistral, "LETTER_MODE", "phrase")
    db = {"writing_words": [{"word": "CHAT"}], "voices": [{"slug": "test", "voice_id": "v1"}]}
    meta = tts_mistral.generate_item("test", "lettres/T", text="C'est un té.", client=Client(), db=db)
    assert calls == ["C'est un té."]
    assert meta["method"] == "sentence"
    assert meta["text"] == "té"


def test_letter_phrase_from_json_comes_first(monkeypatch):
    monkeypatch.setattr(tts_mistral, "LETTER_MODE", "phrase")
    monkeypatch.setattr(tts_mistral, "letter_specs", lambda: {"E": {"text": "euh", "phonemes": None, "phrase": "Il faut un e."}})
    items = {item["id"]: item for item in tts_mistral.list_generation_items({"writing_words": [{"word": "CHAT"}]})}
    assert items["lettres/E"]["carriers"][0] == "Il faut un e."


def test_all_words_have_an_accented_sentence():
    from services.catalog import word_phrases
    from services.storage import load_db
    known = word_phrases()
    db = load_db()
    missing = [w["mot"] for w in tts_mistral.words_for(db, "Tout") if tts_mistral.word_slug(w["mot"]) not in known]
    assert missing == []


def test_letters_use_generic_voice_words_use_clone(tmp_path, monkeypatch):
    used = []

    class Speech:
        def complete(self, **kwargs):
            used.append((kwargs["input"], kwargs["voice_id"]))

            class Response:
                audio_data = _wav_b64(0.5)

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    monkeypatch.setattr(tts_mistral, "voices_audio_dir", lambda: str(tmp_path))
    db = {"writing_words": [{"word": "CHAT"}], "voices": [{"slug": "test", "voice_id": "clone"}]}
    tts_mistral.generate_item("test", "lettres/B", client=Client(), db=db)
    tts_mistral.generate_item("test", "mots/chat", client=Client(), db=db)
    assert used[0] == ("Il faut un bé.", tts_mistral.LETTER_VOICE_ID)
    assert used[1] == ("C'est un chat.", "clone")


def test_letter_sentence_that_runs_on_is_rejected(tmp_path):
    calls = []

    class Speech:
        def complete(self, **kwargs):
            calls.append(kwargs["input"])
            seconds = 4.4 if "euh" in kwargs["input"] else 1.8

            class Response:
                audio_data = _wav_b64(seconds)

            return Response()

    class Client:
        def __init__(self):
            self.audio = type("Audio", (), {"speech": Speech()})()

    meta = tts_mistral.synthesize(
        "euh", "v", str(tmp_path / "E.wav"), client=Client(), max_seconds=1.6,
        carriers=["Il faut un euh.", "La lettre suivante est un E."], keep_sentence=True, sentence_limit=2.8,
    )
    assert meta["carrier_text"] == "La lettre suivante est un E."
    assert meta["duration"] == 1.8


def test_tapped_letter_speaks_only_in_copy_levels():
    from services import mots_flow
    audio = mots_flow._audio("CHAT", list("CHAT"), "martin")
    assert audio["tap_when"] == "copy_correct"
    items = {item["id"]: item for item in tts_mistral.list_generation_items({"writing_words": [{"word": "CHAT"}]})}
    assert items["touches/B"]["carriers"][0] == "C'est un B."


class _FakeChat:
    def __init__(self, answer):
        self.answer = answer

    def complete(self, **kwargs):
        answer = self.answer

        class Message:
            content = answer

        class Choice:
            message = Message()

        class Response:
            choices = [Choice()]

        return Response()


def _chat_client(answer):
    return type("Client", (), {"chat": _FakeChat(answer)})()


def test_suggest_word_phrase_keeps_accents():
    assert tts_mistral.suggest_word_phrase("ARAIGNEE", client=_chat_client("« C'est une araignée. »")) == "C'est une araignée."
    assert tts_mistral.suggest_word_phrase("FEU D ARTIFICE", client=_chat_client("C'est un feu d'artifice")) == "C'est un feu d'artifice."


def test_suggest_word_phrase_rejects_another_word():
    assert tts_mistral.suggest_word_phrase("DRAGON", client=_chat_client("C'est un dinosaure.")) is None


def test_word_phrase_saved_with_the_word_is_used():
    items = {item["id"]: item for item in tts_mistral.list_generation_items(
        {"writing_words": [{"word": "HERISSON", "phrase": "C'est un hérisson."}]}
    )}
    assert items["mots/herisson"]["carriers"][0] == "C'est un hérisson."
