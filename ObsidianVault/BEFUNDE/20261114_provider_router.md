---
datum: 2026-11-14
typ: befund
quelle: code
status: bestätigt
tags: [feature-a, provider-router, tts-1-entfernung, validierung]
---

# Umsetzung Feature A: Multi-Provider-Router + tts-1-Entfernung

## Ausgangslage

Planung in `PROJEKT/20261114_provider_router_chat_helper.md`. Ziel: Router-
Modus `all` mit Provider-Praefixen, `tts-1` komplett entfernen.

## Vorgehen

`main.py` um `resolve_voice()` und `PROVIDER_PREFIXES` erweitert,
Defaults auf `edgetts` umgestellt, Tests angepasst und ergaenzt, Live-Check
gegen den echten Server, pygount-Lauf.

## Ergebnis

### Code-Aenderungen

| Element | Stand vorher | Stand nachher |
|---------|--------------|---------------|
| `VALID_MODELS` | `{"tts-1","edgetts"}` | `{"edgetts","all"}` |
| `TTSRequest.model` Default | `"tts-1"` | `"edgetts"` |
| `PROVIDER_PREFIXES` | — | `{"etts":"edgetts","edgetts":"edgetts"}` (+ kommentierte Platzhalter cb/qwen/at) |
| `resolve_voice()` | — | Direktmodus unveraendert; all-Modus splittet am ersten `:`, validiert Praefix gegen Mapping |
| `parse_model_config()` | — | schreibt zusaetzlich `_model` ins Config-Dict (fuer resolve_voice) |

### Fehlerpfade im all-Modus

| Fall | HTTP | detail |
|------|------|--------|
| kein `:` | 422 | `voice: im all-Modus wird 'provider:voice_id' erwartet, bekam '...'` |
| leerer voice_id | 422 | `voice: leerer voice_id nach Präfix '...'` |
| unbekanntes Praefix | 422 | `voice: unbekanntes Provider-Präfix '...' (bekannt: edgetts, etts)` |

### Live-Verifikation

```
[all + etts:]     -> HTTP 200, Log: voice=de-DE-KatjaNeural (Praefix abgespalten)
[all ohne Praefix] -> HTTP 422 {"detail":"voice: im all-Modus wird 'provider:voice_id' erwartet..."}
[tts-1]            -> HTTP 422 {"detail":"model: unbekannter Modellname 'tts-1' (zulaessig: all, edgetts)"}
```

### Tests

```
pytest -m "not network" -q -> 30 passed, 1 deselected
```

+4 neue Tests gegenueber dem Vorzhustand: `test_model_tts1_now_rejected`,
`test_model_all_requires_prefix`, `test_model_all_unknown_prefix_returns_422`,
`test_model_all_valid_prefix_with_narrator_voice`. Bestehende Parametrisierung
auf `edgetts`/`EdgeTTS`/`ALL`/`all` umgestellt, Array-Fall gegen `edgetts`.

### pygount

Kern 469 -> **527 Code-Zeilen** (+58), davon main.py +~70 (Router+Parser),
tests +~25.

## Bewertung

Feature A wie spezifiziert. Zwei Punkte fallen auf:

1. **`_model` als versteckter Schluessel** (`config["_model"]`): pragmatisch,
   aber ein bisschen hacky. Alternativ waere ein Tupel-Rueckgabewert
   `(config, model_name)`. Fuer den aktuellen Umfang ok, steht aber hier.
2. **`narrator_voice` im all-Modus:** wird von `resolve_voice()` ebenfalls
   geprueft, weil `generate_speech()` den aufgeloesten Wert in `config`
   zurueckschreibt. Reihenfolge: parse_model_config -> resolve_voice. Passt.

## Konsequenz

- Zwischen-Commit 2 als Sicherheitsnetz erstellt.
- Weiter mit Feature B (Chat-Helfer).