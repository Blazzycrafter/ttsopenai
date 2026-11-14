---
datum: 2026-11-14
typ: projekt
quelle: session
status: neu
tags: [feature, provider-router, chat-helper, models-endpoint, zwischen-commits]
---

# Feature A+B: Multi-Provider-Router und algorithmischer Chat-Helfer

## Ausgangslage

`main.py` kennt nur ein Modell (`edgetts`, frueher `tts-1`) und einen Endpoint.
Fuer SillyTavern-Kompatibilitaet und zukuenftige Backends brauchen wir:
- einen Router-Modus, der Stimmen ueber Provider-Praefixe adressiert
  (`etts:de-DE-KatjaNeural`),
- einen Chat-Completions-Endpoint als "algorithmischen Helfer", mit dem man
  Stimmenlisten und fertige Config-JSONs generieren kann.

## Git-Strategie

Drei Commits als Sicherheitsnetz (Push bleibt ausdruecklich weg):
1. Planung (diese Notiz)
2. Feature A: Router + `tts-1`-Entfernung + Tests
3. Feature B: Chat-Helfer + finaler Check + Vault-Abschluss

## Betroffene Stellen durch `tts-1`-Entfernung

| Datei | Stelle | Aktion |
|-------|--------|--------|
| main.py | `VALID_MODELS` | zu `{"edgetts", "all"}` |
| main.py | `TTSRequest.model` Default | `"tts-1"` -> `"edgetts"` |
| tests/test_tts.py | Parametrisierung `["tts-1","edgetts","TTS-1","EdgeTTS"]` | auf `edgetts`/`EdgeTTS` anpassen |
| tests/test_tts.py | Array-Test `'["tts-1"]'` | gegen `["edgetts"]` tauschen |
| Vault | `PROJEKT/20261114_model_config_parser.md`, `BEFUNDE/20261114_model_config_parser.md` | historische Notizen bleiben unangetastet (sie dokumentieren den Zustand VOR dieser Aenderung); neuer Befund ergaenzt |

Kein README-/AGENTS.md-Edit noetig — dort steht `tts-1` nicht. (Sollte aber
im Abschluss-Befund vermerkt werden.)

## Feature A: Router-Modus

### Datenmodell

```python
PROVIDER_PREFIXES = {"etts": "edgetts", "edgetts": "edgetts"}
VALID_MODELS = {"edgetts", "all"}
```

- Direktmodus `edgetts`: `voice` ist ein reiner EdgeTTS-Stimmname
  (`de-DE-KatjaNeural`). Keine Aenderung gegenueber heute.
- Router-Modus `all`: `voice` muss `provider:voice_id` sein.
  - `provider` wird ueber `PROVIDER_PREFIXES` aufgelöst.
  - Fehlendes `:` / leerer `voice_id` / unbekanntes Praefix ->
    `_error()` rot + `HTTPException(422)`.
- `narrator_voice` im JSON folgt derselben Regel im `all`-Modus.

### Provider-Aufloesung

`resolve_voice(provider_or_name)` -> `(provider_key, voice_id)`:
- ohne `:` -> `("edgetts", name)` (Direktmodus)
- mit `:` -> `PROVIDER_PREFIXES[prefix]` oder 422

Der Worker bekommt weiterhin nur die Stimme (die Pipeline ist aktuell nur
edge-tts), aber die Aufloesung dient der Validierung und zukuenftigen
Erweiterung (cb/qwen/at).

## Feature B: Chat-Helfer

### Endpoints (Port 8001)

```
GET  /v1/models            -> OpenAI-kompatible Modellliste
POST /v1/chat/completions  -> algorithmischer Helfer, non-streaming + SSE
```

### `GET /v1/models`

OpenAI-Shape: `{"object":"list","data":[{"id":"edgetts",...},{"id":"all",...}]}`.
Hier steht bewusst KEIN `tts-1` mehr — das Modell gibt es nicht. Fuer
SillyTavern-Checks reicht die Liste mit den echten IDs.

### `POST /v1/chat/completions`

- Payload: Standard-OpenAI (`messages`, `model`, `stream`).
- **Kontext-Ignorierung:** es wird ausschliesslich die LETZTE Nachricht mit
  `role=="user"` ausgewertet. System-Prompts, Character-Cards, Verlauf
  werden verworfen (Security + Einfachheit).
- `stream: false` -> normales JSON.
- `stream: true` -> SSE: `data: {...}\n\n` pro Chunk, Abschluss
  `data: [DONE]\n\n`.

### Befehle (letzte User-Nachricht, ohne fuehrenden Punkt)

| Befehl | Beschreibung |
|--------|--------------|
| `help` | Liste Befehle + Modelle + Provider-Praefixe + JSON-Felder |
| `voices:<provider>` | EdgeTTS-Stimmen via `edge_tts.list_voices()`, optional Filter (`voices:edgetts de-DE`), Antwort als Uebersicht + kommagetrennte Liste (mit `etts:`-Praefix fuer `all`) |
| Key-Value | `model=all narrator=etts:de-DE-ConradNeural format=mp3 workers=4` -> validierter JSON-Einzeiler fuer das `model`-Feld |
| unbekannter Provider bei voices | klare Statusmeldung ("Provider X noch nicht implementiert") |

**Key-Value-Generator:**
- Schluessel: `model`, `narrator`/`narrator_voice`, `format`/`audio_format`,
  `workers`/`max_workers`, `split_mode`.
- Validierung: `model` muss in `{edgetts, all}`; bei `all` muss `narrator`
  ein gueltiges `provider:`-Praefix haben; `tts-1` wird abgelehnt;
  `format` in `{mp3, ogg, wav}`; `workers` int.
- Output: fertiger JSON-Einzeiler, ready fuer das `model`-Feld.

## Testplan

Feature A:
- bestehende String-Tests auf `edgetts`/`EdgeTTS` umstellen
- `tts-1` -> 422 (neu)
- `all` + gueltiges `etts:` Praefix (inkl. `narrator_voice`) -> 200
- `all` ohne Praefix / unbekanntes Praefix -> 422

Feature B:
- `GET /v1/models` Shape + enthaltene IDs
- `help` -> erwaehnt `edgetts`, `all`, `etts:`, keine `tts-1`
- `voices:edgetts` gemockt -> Liste + kommagetrennte Form
- Key-Value-Generator -> valides JSON, `tts-1` abgelehnt
- System-Prompt ignorieren: letzte user-message gewinnt
- SSE-Streaming: `[DONE]` und mindestens ein `data:`-Chunk

## Risiken

- **`edge_tts.list_voices()` ist async** (Coroutine). Im Chat-Helper korrekt
  `await`en, sonst "coroutine was never awaited".
- **SSE mit StreamingResponse**: Content-Type `text/event-stream`, danach
  kein zusaetzliches Schreiben. Request-ID mitloggen.
- **`tts-1`-Ablehnung**: SillyTavern sendet eventuell `"tts-1"`. Das ist
  bewusst so — der Helfer liefert dafuer `help`/Generierung, der TTS-Client
  muss auf `edgetts` umgestellt werden. Wird im Abschluss-Befund vermerkt.
- **`VALID_MODELS` ersetzt `tts-1` komplett** — keine Rueckwaerts-
  kompatibilitaet, Gewollt.

## Status: UMGESETZT (Feature A + B)

- Zwischen-Commit 1: `90012d5` Planung
- Zwischen-Commit 2: `6a08c3d` Feature A Provider-Router
- Abschluss-Commit 3: diese Datei

Befunde: `BEFUNDE/20261114_provider_router.md`,
`BEFUNDE/20261114_chat_helper.md`.
Kernwachstum: 469 -> 758 Code-Zeilen (+289). Tests: 37 passed offline.