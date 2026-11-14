"""Tests for the text splitter and the OpenAI-compatible speech endpoint."""
import asyncio

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from edgytts import MP3_SILENCE_FRAME, split_text_hierarchical as split
from main import app

MP3_MAGIC = (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")


# --- splitter -------------------------------------------------------------
@pytest.mark.parametrize("text,limit", [
    ("Erster Satz. Zweiter Satz! Eine Frage? Ja.", 20),
    ("Ein langer Satz ohne jedes Satzzeichen der einfach weiter laeuft", 15),
    ("Wort", 100),
    ("Unteilbarwortohnejedeleerzeichenundsehrlang", 10),
])
def test_split_is_lossless_and_nonempty(text, limit):
    """Characters survive in order; unbreakable words may be hard-cut."""
    chunks = split(text, limit)
    assert "".join(chunks).replace(" ", "") == text.replace(" ", "")
    assert all(c.strip() for c in chunks)


def test_split_respects_limit_when_breakable():
    text = "Erster Satz hier. Zweiter Satz auch! Und eine Frage? Ja."
    assert all(len(c) <= 60 for c in split(text, 60))


def test_split_collapses_whitespace():
    assert split("a   b\n\tc", 100) == ["a b c"]


def test_split_empty_yields_nothing():
    assert split("   ", 50) == []


def test_silence_frame_is_a_valid_mp3_frame():
    assert MP3_SILENCE_FRAME[:2] in MP3_MAGIC


# --- endpoint -------------------------------------------------------------
@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.mark.network
def test_speech_streams_mp3(client):
    r = client.post("/v1/audio/speech",
                    json={"input": "Hallo, dies ist ein Test.", "voice": "de-DE-KatjaNeural"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/mpeg"
    assert len(r.content) > 1000
    assert r.content[:2] in MP3_MAGIC or r.content[:3] == b"ID3"


def test_speech_requires_input(client):
    assert client.post("/v1/audio/speech", json={"voice": "de-DE-KatjaNeural"}).status_code == 422


@pytest.mark.parametrize("speed,rate", [(1.0, "+0%"), (1.5, "+50%"), (0.8, "-20%")])
def test_speed_maps_to_edge_rate(monkeypatch, client, speed, rate):
    """speed -> edge-tts rate string, without hitting the network."""
    seen = {}

    class FakeCommunicate:
        def __init__(self, text, voice, rate):
            seen.update(text=text, voice=voice, rate=rate)

        async def stream(self):
            yield {"type": "audio", "data": MP3_SILENCE_FRAME}

    monkeypatch.setattr("main.edge_tts.Communicate", FakeCommunicate)
    r = client.post("/v1/audio/speech", json={"input": "hi", "speed": speed})
    assert r.status_code == 200
    assert seen["rate"] == rate
    assert r.content == MP3_SILENCE_FRAME


@pytest.mark.parametrize("text", [
    "Ein Satz. Noch ein Satz! Und eine Frage?",   # breaks into multiple chunks
    "Ein einzelner Satz ohne Punkt der trotzdem sehr lang ist um das Limit zu ueberschreiten",
])
def test_split_path_is_used_and_lossless(monkeypatch, client, text):
    """The new streaming path must chunk the input and reassemble exactly."""
    calls = []

    class FakeCommunicate:
        def __init__(self, t, voice, rate=None):
            calls.append(t)

        async def stream(self):
            yield {"type": "audio", "data": MP3_SILENCE_FRAME}

    monkeypatch.setattr("main.edge_tts.Communicate", FakeCommunicate)
    r = client.post("/v1/audio/speech", json={"input": text})
    assert r.status_code == 200
    # every character survives, in order
    assert "".join(calls).replace(" ", "") == text.replace(" ", "")
    assert len(calls) >= 1


def test_prebuffer_flag_emits_silence_first(monkeypatch, client):
    """prebuffer:true prepends the MP3 silence frames before real audio."""
    class FakeCommunicate:
        def __init__(self, t, voice, rate=None):
            pass

        async def stream(self):
            yield {"type": "audio", "data": b"\xff\xfbREALAUDIO"}

    monkeypatch.setattr("main.edge_tts.Communicate", FakeCommunicate)
    r = client.post("/v1/audio/speech", json={"input": "x", "prebuffer": True})
    assert r.status_code == 200
    assert r.content.startswith(MP3_SILENCE_FRAME)
    assert b"REALAUDIO" in r.content


# --- retry logic ----------------------------------------------------------
def test_worker_retries_after_chunk_error(monkeypatch):
    """Ein Chunk-Fehler im ersten Versuch wird erneut versucht und klappt dann.

    Simuliert: edge-tts wirft beim ersten Aufruf, beim zweiten liefert es
    Audio. Der Worker soll genau zwei Versuche brauchen und am Ende die
    Audio-Daten ausliefern — ohne den Stream abzubrechen.
    """
    import main as main_module

    calls = {"count": 0}

    class FlakyCommunicate:
        def __init__(self, text, voice, rate=None):
            calls["count"] += 1
            self.should_fail = calls["count"] == 1

        async def stream(self):
            if self.should_fail:
                raise RuntimeError("simulierter edge-tts Fehler (401)")
            yield {"type": "audio", "data": MP3_SILENCE_FRAME}

    monkeypatch.setattr(main_module.edge_tts, "Communicate", FlakyCommunicate)

    # asyncio.sleep abfangen, damit der Test nicht echte 0.5s wartet
    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(main_module.asyncio, "sleep", fake_sleep)

    buffer = {}
    cond = asyncio.Condition()

    async def run():
        await main_module.process_chunk_worker(
            index=0,
            chunk="Test chunk",
            voice="de-DE-KatjaNeural",
            rate_str="+0%",
            target_format="mp3",
            request_id="test1234",
            audio_buffer=buffer,
            buffer_cond=cond,
        )
        return dict(buffer)

    result = asyncio.run(run())

    assert calls["count"] == 2, f"erwartet 2 Versuche, war {calls['count']}"
    assert sleeps == [0.5], f"erwartet Backoff 0.5s, war {sleeps}"
    assert result[0] == MP3_SILENCE_FRAME


def test_worker_raises_after_all_retries_exhausted(monkeypatch):
    """Nach MAX_RETRIES Fehlversuchen wirft der Worker die Exception weiter.

    Stellt sicher, dass ein permanenter edge-tts-Fehler nicht stillschweigend
    als Leere durchgereicht wird.
    """
    import main as main_module

    calls = {"count": 0}

    class AlwaysFailingCommunicate:
        def __init__(self, text, voice, rate=None):
            calls["count"] += 1

        async def stream(self):
            if True:
                raise RuntimeError("permanenter Fehler")
            yield  # macht stream() zum Async-Generator

    monkeypatch.setattr(main_module.edge_tts, "Communicate", AlwaysFailingCommunicate)

    sleeps = []

    async def fake_sleep(seconds):
        sleeps.append(seconds)

    monkeypatch.setattr(main_module.asyncio, "sleep", fake_sleep)

    buffer = {}
    cond = asyncio.Condition()

    async def run():
        await main_module.process_chunk_worker(
            index=0,
            chunk="Test chunk",
            voice="de-DE-KatjaNeural",
            rate_str="+0%",
            target_format="mp3",
            request_id="test1234",
            audio_buffer=buffer,
            buffer_cond=cond,
        )

    with pytest.raises(RuntimeError, match="permanenter Fehler"):
        asyncio.run(run())

    assert calls["count"] == main_module.MAX_RETRIES
    # Backoff laeuft NUR zwischen den Versuchen, nicht nach dem letzten
    assert sleeps == list(main_module.BACKOFF_SECONDS[:-1])


# --- model config parser --------------------------------------------------
def _strict_client():
    """TestClient ohne raise_server_exceptions, damit HTTPException(422)
    als Response-Objekt zurueckkommt und nicht der Test abortet."""
    return TestClient(app, raise_server_exceptions=False)


def test_model_config_json_overrides(client):
    """Gueltiges JSON im model-Feld: narrator_voice/audio_format/max_workers
    ueberschreiben die Request-Defaults."""
    seen = {}

    class FakeCommunicate:
        def __init__(self, text, voice, rate=None):
            seen.update(text=text, voice=voice)

        async def stream(self):
            yield {"type": "audio", "data": MP3_SILENCE_FRAME}

    class Ctx:
        def __enter__(self):
            import main as m
            self._orig = m.edge_tts.Communicate
            m.edge_tts.Communicate = FakeCommunicate
            return self

        def __exit__(self, *a):
            import main as m
            m.edge_tts.Communicate = self._orig

    with Ctx():
        with _strict_client() as c:
            cfg = ("{\"model\":\"edgetts\",\"narrator_voice\":\"de-DE-ConradNeural\","
                   "\"audio_format\":\"ogg\",\"max_workers\":3}")
            r = c.post("/v1/audio/speech", json={"input": "hi", "model": cfg})

    assert r.status_code == 200
    assert seen["voice"] == "de-DE-ConradNeural"


@pytest.mark.parametrize("model", ["edgetts", "EdgeTTS", "ALL", "all"])
def test_model_plain_string_accepted(monkeypatch, client, model):
    """Reiner Modell-String (case-insensitive) wird akzeptiert."""
    class FakeCommunicate:
        def __init__(self, t, voice, rate=None):
            pass

        async def stream(self):
            yield {"type": "audio", "data": MP3_SILENCE_FRAME}

    monkeypatch.setattr("main.edge_tts.Communicate", FakeCommunicate)
    payload = {"input": "hi", "model": model}
    if model.lower() == "all":
        payload["voice"] = "etts:de-DE-KatjaNeural"
    r = client.post("/v1/audio/speech", json=payload)
    assert r.status_code == 200


def test_model_tts1_now_rejected():
    """"tts-1" ist entfernt -> HTTP 422."""
    with _strict_client() as c:
        r = c.post("/v1/audio/speech", json={"input": "hi", "model": "tts-1"})
    assert r.status_code == 422
    assert "unbekannt" in r.json()["detail"].lower() or "tts-1" in r.json()["detail"]


def test_model_all_requires_prefix(client):
    """"all"-Modus ohne Präfix -> HTTP 422."""
    r = client.post("/v1/audio/speech",
                    json={"input": "hi", "model": "all", "voice": "de-DE-KatjaNeural"})
    assert r.status_code == 422


def test_model_all_unknown_prefix_returns_422():
    """"all"-Modus mit unbekanntem Praefix -> HTTP 422."""
    with _strict_client() as c:
        r = c.post("/v1/audio/speech",
                   json={"input": "hi", "model": "all", "voice": "cb:de-DE-KatjaNeural"})
    assert r.status_code == 422
    assert "Präfix" in r.json()["detail"] or "prefix" in r.json()["detail"].lower()


def test_model_all_valid_prefix_with_narrator_voice(monkeypatch):
    """"all"-Modus im JSON mit narrator_voice -> Praefix wird aufgeloest."""
    seen = {}

    class FakeCommunicate:
        def __init__(self, text, voice, rate=None):
            seen.update(voice=voice)

        async def stream(self):
            yield {"type": "audio", "data": MP3_SILENCE_FRAME}

    monkeypatch.setattr("main.edge_tts.Communicate", FakeCommunicate)
    cfg = '{"model":"all","narrator_voice":"etts:de-DE-ConradNeural"}'
    with _strict_client() as c:
        r = c.post("/v1/audio/speech", json={"input": "hi", "model": cfg})
    assert r.status_code == 200
    assert seen["voice"] == "de-DE-ConradNeural"


def test_model_broken_json_returns_422():
    """Kaputtes JSON im model-Feld -> HTTP 422."""
    with _strict_client() as c:
        r = c.post("/v1/audio/speech",
                   json={"input": "hi", "model": "{not valid json"})
    assert r.status_code == 422
    assert "ungueltiges JSON" in r.json()["detail"] or "model" in r.json()["detail"]


def test_model_unknown_name_returns_422():
    """Unbekannter Modellname (reiner String) -> HTTP 422."""
    with _strict_client() as c:
        r = c.post("/v1/audio/speech",
                   json={"input": "hi", "model": "whisper-xl"})
    assert r.status_code == 422
    assert "unbekannt" in r.json()["detail"].lower()


def test_model_json_array_returns_422():
    """JSON-Array statt Objekt -> HTTP 422."""
    with _strict_client() as c:
        r = c.post("/v1/audio/speech",
                   json={"input": "hi", "model": '["edgetts"]'})
    assert r.status_code == 422


def test_parse_model_config_unit():
    """Direkter Unit-Test des Parsers (ohne HTTP)."""
    import main as m

    defaults = {"voice": "de-DE-KatjaNeural", "audio_format": "mp3", "max_workers": 10}

    cfg = m.parse_model_config('{"model":"edgetts","max_workers":2}', defaults, "t1")
    assert cfg["max_workers"] == 2
    assert cfg["audio_format"] == "mp3"  # nicht ueberschrieben

    cfg = m.parse_model_config("edgetts", defaults, "t2")
    assert cfg["_model"] == "edgetts"
    assert cfg["max_workers"] == 10

    with pytest.raises(HTTPException) as ei:
        m.parse_model_config("{kaputt", defaults, "t3")
    assert ei.value.status_code == 422
