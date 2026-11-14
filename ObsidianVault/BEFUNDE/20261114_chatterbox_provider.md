---
datum: 2026-11-14
typ: befund
quelle: code
status: bestaetigt
tags: [feature, chatterbox, provider-router, externer-server]
---

# Umsetzung: Chatterbox-Provider-Route (cb)

## Ausgangslage

Router um den Provider `chatterbox` erweitern, Vorbereitung auf
https://github.com/devnen/Chatterbox-TTS-Server. Ziel: Stimmen ueber
`cb:`-Praefix im `all`-Modus ansprechen koennen.

## Vorgehen

Spezifikation des Chatterbox-Servers per gh/web ausgewertet, dann
Provider-Praefix, Aufruf-Funktion und Routing ergaenzt; Tests + Live-Check.

## Ergebnis

### Chatterbox-API (aus dem Repository)

| Element | Wert |
|---------|------|
| OpenAI-kompatibel | `POST /v1/audio/speech` |
| Felder | `model`, `input`, `voice` (Dateiname unter voices/), `response_format` (wav/opus/mp3), `speed`, `seed`, `language` |
| Default-Voice | `default_sample.wav` |
| Default-Port | 8000 (`config.py`: `"port": 8000`) |
| Stimmenliste | `GET /v1/audio/voices` |

Der Server chunkt selbst (chunk_size=120), unser Router schickt den Text
pro Aufruf durch.

### Code-Aenderungen in main.py

- `PROVIDER_PREFIXES` um `"cb"` und `"chatterbox"` ergaenzt.
- `CB_BASE_URL` (Default `http://127.0.0.1:8000`), `CB_DEFAULT_VOICE`
  (`default_sample.wav`), `CB_TIMEOUT` (60s) — alle per Umgebungsvariable
  ueberschreibbar.
- `_call_chatterbox()`: POST an `/v1/audio/speech`, Fehler -> rotes Log +
  raise.
- `_check_chatterbox_available()`: Preflight vor dem StreamingResponse,
  sonst gabe es einen abgebrochenen Body statt klarer Fehlermeldung.
- `stream_tts_chatterbox()`: chunkweiser Abruf mit Retry/Backoff wie im
  EdgeTTS-Pfad.
- `resolve_voice()` liefert jetzt `(provider_key, voice_id)`; im
  Chat-Helfer ergaenzt (`voices:cb` fragt `/v1/audio/voices` ab).

### Fehlerfaeden

| Fall | Verhalten |
|------|-----------|
| Chatterbox-Server lauft nicht | HTTP 503, `{"detail":"Chatterbox-Server unter ... nicht erreichbar: ..."}` |
| `cb:` ohne Dateiname | 422 (leerer voice_id) |
| `cb:` mit unbekanntem Provider | 422 (unbekanntes Praefix) |

### Live-Verifikation (echter Server auf Port 8004)

Nach Installation des Chatterbox-Servers wurde der Router gegen den
laufenden Server getestet:

```
[cb:Abigail.wav] -> HTTP 200, 18189 bytes MP3 (End-to-End ueber den Router)
[voices:cb Ab]   -> 2 Stimmen (Abigail.wav, Gabriel.wav), kommagetrennt mit cb:-Praefix
[edgetts normal] -> HTTP 200 (keine Regression)
```

Achtung: Der Chatterbox-Server laeuft hier auf **Port 8004** (nicht 8000).
Der Default `CB_BASE_URL` in main.py ist auf `http://127.0.0.1:8004`
gesetzt; bei Bedarf per Umgebungsvariable ueberschreiben.

### Voice-Validierung im Preflight

`_check_chatterbox_available()` holt die Stimmenliste und prueft, ob die
angeforderte Stimme existiert. Fehlt sie, kommt ein sauberer HTTP 404 mit
den verfuegbaren Namen statt eines abgebrochenen Streams:

```
cb:default_sample.wav -> 404 {"detail":"Stimme 'default_sample.wav' nicht auf
  dem Chatterbox-Server (verfuegbar: Abigail.wav, Adrian.wav, ...)"}
```

Wichtig: `default_sample.wav` existiert auf diesem Server NICHT. Echte
Stimmen sind z.B. `Abigail.wav`, `Adrian.wav`, `Alexander.wav`.

### Live-Verifikation (final)

```
cb:Abigail.wav          -> HTTP 200, 21069 bytes MP3
cb + split_mode=none    -> HTTP 200, 7341 bytes
edgetts                 -> HTTP 200 (keine Regression)
Chatterbox weg          -> HTTP 503 "nicht erreichbar"
```

Voices-Liste liefert reine Strings (`Abigail.wav`), keine Objekte — der
Parser in `_list_provider_voices()` behandelt beide Formate.

### Tests

```
pytest -m "not network" -q -> 41 passed, 1 deselected
```

Zusaetzlich behobener Bug: `_handle_chat_text()` war synchron und rief
`asyncio.run()` auf, obwohl der aufrufende Endpoint bereits in einem
Event-Loop laeuft → `RuntimeError: asyncio.run() cannot be called from a
running event loop`. Jetzt async + `await _list_provider_voices(...)`.

### pygount

Kern 853 -> **984 Code-Zeilen** (+131), davon main.py ~+7, tests +~4.

## Bewertung

Routing steht, ohne das bestehende Verhalten zu veraendern. Wichtige
Entscheidung: Preflight-Check VOR dem StreamingResponse. Ohne ihn lieferte
ein stiller Stream-Abbruch HTTP 200 mit leerem Body — fuer SillyTavern
unbrauchbar.

Offene Punkte:
- Echter End-to-End-Test gegen einen laufenden Chatterbox-Server fehlt
  (Server war waehrend der Umsetzung nicht installiert).
- `voices:cb` ist implementiert, aber ungetestet (benoetigt laufenden
  Server).

## Konsequenz

- Commit erstellt (ohne Push).
- [[AGENTS/_Stand]] aktualisiert.
- Beim ersten echten Test: Server starten, dann
  `curl -X POST .../v1/audio/speech -d '{"input":"Hallo","model":"all","voice":"cb:default_sample.wav"}'`.