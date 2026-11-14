# ttsopenai

OpenAI-compatible Text-to-Speech proxy backed by Microsoft **edge-tts**, plus a
low-latency streaming playback experiment.

## Contents

| File | Purpose |
|------|---------|
| `main.py` | FastAPI server exposing `POST /v1/audio/speech` (OpenAI TTS API shape), streaming MP3 from `edge_tts.Communicate` |
| `edgytts.py` | Standalone async streaming engine: hierarchical text splitting, MP3 silence pre-buffer, pipes `edge-tts` CLI output straight into `mpvnet`/`mpv` |

## Architecture

**`main.py`** — drop-in replacement for the OpenAI `/v1/audio/speech` endpoint.
Accepts `{input, voice, model, speed}`; `speed` is converted to an edge-tts rate
string (`+10%` / `-20%`), and audio chunks are relayed via `StreamingResponse`
with `audio/mpeg`. Runs on `127.0.0.1:8001`.

**`edgytts.py`** — three-stage pipeline:
1. `split_text_hierarchical()` — chunks text at sentence boundaries (`.!?`),
   falling back to word boundaries, then a hard cut at `max_chars`.
2. `generate_edge_tts_pipe()` — spawns the `edge-tts` CLI per chunk and streams
   stdout in 4 KB reads.
3. `audio_stream_engine()` — emits ~0.3 s of valid MP3 silence frames first so
   the player opens its audio device before real data arrives, avoiding the
   initial dropout, then seamlessly switches to TTS output.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
```

## Usage

Server:

```bash
python main.py
curl -X POST http://127.0.0.1:8001/v1/audio/speech \
  -H "Content-Type: application/json" \
  -d '{"input":"Hallo Welt","voice":"de-DE-KatjaNeural"}' --output out.mp3
```

Direct playback demo (requires `mpvnet` or `mpv` on PATH):

```bash
python edgytts.py
```

## Tests

```bash
pytest                      # full suite
pytest -m "not network"     # offline only (what CI runs)
```

## Dokumentation & Wissensablage

Alle Befunde, Entscheidungen und Notizen liegen im Obsidian-Vault unter
`ObsidianVault/` (BEFUNDE/, WISSEN/, PROJEKT/). Arbeitsregeln für Agenten
stehen in `AGENTS.md`; der aktuelle Wissenstand in `ObsidianVault/AGENTS/_Stand.md`.

## Notes

- Default voice: `de-DE-KatjaNeural`. List all: `edge-tts --list-voices`.
- The `model` field is accepted for OpenAI client compatibility and ignored.
