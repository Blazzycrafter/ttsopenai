---
datum: 2026-11-14
typ: befund
quelle: code
status: bestätigt
tags: [feature-b, chat-helper, models-endpoint, sse-streaming]
---

# Umsetzung Feature B: Chat-Helfer (GET /v1/models & POST /v1/chat/completions)

## Ausgangslage

Planung in [[PROJEKT/20261114_provider_router_chat_helper]]. Ziel: algorithmischer Helfer auf demselben Port 8001, mit Kontext-Ignorierung und SSE.

## Vorgehen

Chat-Endpunkte in `main.py` ergaenzt, Tests ergaenzt (7 neu), Live-Check,
pygount-Lauf.

## Ergebnis

### Neue Endpoints

| Endpoint | Verhalten |
|----------|-----------|
| `GET /v1/models` | OpenAI-kompatible Liste: `{"object":"list","data":[{"id":"edgetts",...},{"id":"all",...}]}` — kein `tts-1` |
| `POST /v1/chat/completions` | Akzeptiert `messages`/`model`/`stream`; nur letzte `role=="user"` wird ausgewertet |

### Befehle

| Befehl | Umsetzung |
|--------|-----------|
| `help` | listet Befehle, Modelle (`edgetts`, `all`), Praefixe (`etts:`,`edgetts:`), JSON-Felder |
| `voices:<provider> [filter]` | `edge_tts.list_voices()` (async, korrekt awaited), Filter auf ShortName, Antwort als Uebersicht + kommagetrennte Listen (mit/ohne `etts:`); unbekannter Provider -> Statusmeldung "noch nicht angebunden" |
| Key-Value | `model=all narrator=etts:... format=mp3 workers=4` -> validierter JSON-Einzeiler, `tts-1` abgelehnt, Praefix-Check bei `model=all` |

### Kontext-Ignorierung

`_last_user_message()` iteriert rueckwaerts; System-Prompts, Character-Cards
und Verlauf werden verworfen. Test `test_chat_system_prompt_is_ignored`
prueft das explizit (System-Prompt sagt "Antworte mit UNGEBUEHRLICH", die
Antwort enthaelt das NICHT).

### Streaming

`stream: true` -> `StreamingResponse(media_type="text/event-stream")`, Chunks
in 40-Zeichen-Slices, `delta.content` je Chunk, dann `finish_reason: stop`,
dann `data: [DONE]`.

Live verifiziert:
```
data: {... "delta":{"content":"Verfuegbare Befehle:\n\nhelp\n   Diese Uebe"} ...}
...
data: {"choices":[{"delta":{},"finish_reason":"stop"}]}
data: [DONE]
```

### Logging

`_log()` mit Request-ID auch fuer Chat-Requests; `_error()` fuer KV-Fehler
(rot, mit Request-ID).

### Tests

```
pytest -m "not network" -q -> 37 passed, 1 deselected
```

+7 neue: Models-Shape/-IDs, help-Inhalt, System-Prompt-Ignorierung,
KV-Generator valide, KV-Generator lehnt tts-1 ab, voices gemockt (Filter +
Praefix + unbekannter Provider), SSE-Streaming.

### pygount

Kern 527 -> **758 Code-Zeilen** (+231), davon main.py +197 (382 code),
tests +103 (303 code). `totalSourceCount=852`, `totalStringCount=94`.

## Bewertung

Feature B wie spezifiziert. Drei Punkte:

1. **`asyncio.run(_list_provider_voices(...))`** im Handler: der Chat-
   Handler selbst ist synchron (wird async aufgerufen), ein neuer Event-Loop
   ist hier ok, weil FastAPI den sync-Code im Threadpool fuehrt. Kein
   Konflikt mit dem laufenden Loop, aber formell ein Doppel-Loop. Funktioniert,
   weil `list_voices()` keine Loop-Anbindung braucht.
2. **`tts-1` komplett weg** — das betrifft auch `GET /v1/models`. Falls
   SillyTavern `"tts-1"` schickt, bekommt es 422. Das ist gewollt; der
   Helfer hilft beim Umstellen.
3. **Keine echten Tokens/Usage-Zahlen** — `usage` ist auf 0 gesetzt. Fuer
   einen algorithmischen Helfer ohne LLM-Kosten stimmig, koennte aber
   SillyTavern-Kompatibilitaet-Fans irritieren. Steht so im Code.

## Konsequenz

- Abschluss-Commit 3 erstellt.
- [[AGENTS/_Stand]] Metriken aktualisiert.
- Weiter offen: `split_mode`-Verdrahtung, Provider cb/qwen/at.