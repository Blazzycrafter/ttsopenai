"""Tests for the text splitter and the OpenAI-compatible speech endpoint."""
import pytest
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
