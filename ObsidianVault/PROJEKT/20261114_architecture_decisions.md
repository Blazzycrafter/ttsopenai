---
datum: 2026-11-14
typ: projekt
quelle: session
status: neu
tags:
  - architektur
  - audio_format
  - prebuffer
  - roadmap
---

# Architektur-Entscheidungen & offene Optionen

## Ausgangslage

Die README beschreibt MP3-Durchreichung. Der Code kann OGG/WAV. Das muss
bewusst entschieden werden, damit Client und Server sich nicht auseinanderentwickeln.

## Offene Entscheidungen

### A. Default-`audio_format`

| Option | Pro | Contra |
|--------|-----|--------|
| `ogg` (aktueller Code) | kleiner, fließender bei Streaming | OpenAI-Clients erwarten `audio/mpeg`; muss konvertiert werden |
| `mp3` (README) | maximale Client-Kompatibilität, kein ffmpeg nötig | größer; ffmpeg entfällt nur, wenn explizit `mp3` gewählt |

Empfehlung: `mp3` als Default setzen, `ogg`/`wav` als Opt-in erhalten — so
bleibt der OpenAI-Server kompatibel, Transcoding bleibt ein Feature.

### B. `prebuffer`-Parameter

- Aktuell: deklariert, nie benutzt.
- Optionen:
  1. Implemen­tieren: vor dem ersten echten Chunk `MP3_SILENCE_FRAME` × N
     ausgeben ( analog zu `edgytts.audio_stream_engine()`).
  2. Entfernen, samt Test `test_prebuffer_flag_emits_silence_first`.

Empfehlung: Option 1 nur, wenn tatsächlich ein Nutzer-Fall ihn braucht.
Sonst Option 2 — weniger Flask in der Schnittstelle.

### C. Redundante Split-Funktion

- Option 1: `ttslib.py` anlegen, beide Module importieren.
- Option 2: `edgytts.py` auf `main.py`-Funktionen reduzieren (wenn `edgytts`
  künftig auch HTTP-Endpunkte bekommt).

Empfehlung: Option 1 — geringste Änderung, kein Import-Zyklus-Risiko.

## Nächste Schritte (Reihenfolge)

1. Entscheidung A + B festhalten (diese Datei aktualisieren).
2. README entsprechend korrigieren.
3. `old_main.py` aufräumen (archivieren/löschen).
4. Tests ergänzen: direkter Test für `stream_tts_parallel()` und für das
   `prebuffer`-Verhalten nach Entscheidung.

## Referenzen

- `BEFUNDE/20261114_main_py_quality.md` — Befund
- `AGENTS/_Stand.md` — Wissenstand

Stand: 2026-11-14
