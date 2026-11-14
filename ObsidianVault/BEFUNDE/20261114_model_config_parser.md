---
datum: 2026-11-14
typ: befund
quelle: code
status: bestätigt
tags: [feature, model-config, json-parser, http-exception, validierung]
---

# Umsetzung JSON-Model-Config-Parser (main.py)

## Ausgangslage

Spezifikation in [[PROJEKT/20261114_model_config_parser]]. Ziel: `model`-
Feld als String UND JSON-Konfigurations-Container nutzen, mit Validierung.

## Vorgehen

`parse_model_config()` implementiert, in `generate_speech()` verdrahtet,
Tests ergaenzt, Live-Check + pygount-Lauf.

## Ergebnis

### Implementierte Regeln

| Fall | Beispiel | Verhalten |
|------|----------|-----------|
| JSON-Objekt | `{"model":"edgetts","narrator_voice":"..."}` | Overrides ausgewertet, Defaults bleiben fuer fehlende Schluessel |
| JSON-Array | `["tts-1"]` | HTTP 422 ("JSON muss ein Objekt sein") |
| Kaputtes JSON | `{not json` | HTTP 422 ("ungueltiges JSON (...)"), rotes Log mit raw-Fragment |
| Reiner String | `tts-1`, `edgetts`, `TTS-1`, `EdgeTTS` | case-insensitiv akzeptiert |
| Unbekannter String | `whisper-xl` | HTTP 422 ("unbekannter Modellname") |
| Inners Modell ungueltig | `{"model":"foo"}` | HTTP 422 |
| `audio_format` im JSON | `"ogg"` / `"wav"` / `"mp3"` | sonst HTTP 422 |
| `max_workers` im JSON | int-Wert | sonst HTTP 422 |
| `split_mode` | String | akzeptiert, noch nicht ausgewertet (Platzhalter) |

`VALID_MODELS = {"tts-1", "edgetts"}`. Fehler immer: `_error([rid] ...)` in
ANSI-Rot + `HTTPException(422, detail=...)`.

### Test-Ergebnis

```
pytest -m "not network" -q  ->  26 passed, 1 deselected
```

+9 Tests gegenueber vorher: JSON-Override, 4 Varianten reiner Strings,
kaputtes JSON, unbekannter Name, JSON-Array, direkter Parser-Unit-Test.

### Live-Verifikation (echter Server)

```
2026-11-14 07:45:37.031 [b2138ce3] POST ... voice=de-DE-ConradNeural format=mp3 input='Test mit Config'
2026-11-14 07:45:38.299 [3067f103] model: ungueltiges JSON (...) | raw={not json
2026-11-14 07:45:38.371 [a572afa2] model: unbekannter Modellname 'whisper-xl' (zulaessig: edgetts, tts-1)
```
HTTP 200 bzw. 422, Client-Detail-Nachrichten wie spezifiziert.

### pygount

Kern 354 -> **469 Code-Zeilen** (+115), davon main.py +53, tests +62.
Details: `tests/test_tts.py` 200 code, `main.py` 196 code.

## Bewertung

Wie spezifiziert umgesetzt. Zwei Beobachtungen:

1. **`_strict_client()` im Test**: Der normale `TestClient` wirft bei
   HTTPException ab `raise_server_exceptions=True` selbst die Exception —
   fuer 422-Tests braucht man `raise_server_exceptions=False`, sonst
   abortet der Test mit dem Fehler anstatt die Response zu pruefen. Ist
   im Test-Helfer dokumentiert.
2. **`split_mode` ist Platzhalter** — wird nicht ausgewertet. Offen, siehe
   [[AGENTS/_Stand]].
3. **`audio_format`-Default:** Request-Default ist `mp3`, JSON-Override kann
   auf `ogg`/`wav` wechseln. Konsistent.

## Konsequenz

- [[AGENTS/_Stand]] Metriken-Basis aktualisieren (354 -> 469).
- [[PROJEKT/20261114_model_config_parser]] als umgesetzt markieren.
- Offene Punkte: `split_mode`-Verdrahtung, `narrator_voice`-Alias-
  Dokumentation fuer SillyTavern.