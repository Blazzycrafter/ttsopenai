---
datum: 2026-11-14
typ: befund
quelle: code
status: bestätigt
tags: [feature, logging, retry, request-id, prebuffer]
---

# Umsetzung Logging + Retry (main.py)

## Ausgangslage

Geplant in [[PROJEKT/20261114_logging_retry_feature]]; Ziel war Request-
Logging, rote Fehlerausgabe und per-Chunk-Retry.

## Vorgehen

`main.py` umgesetzt, danach Offline-Tests, Live-Server-Check, pygount-Lauf.

## Ergebnis

### Implementierte Elemente

| Baustein | Wo | Beschreibung |
|----------|----|--------------|
| `_ts()` | main.py | Zeitstempel `YYYY-MM-DD HH:MM:SS.mmm` |
| `_log()` / `_error()` | main.py | normale bzw. ANSI-rote (`\033[91m`) Ausgabe mit Zeitstempel |
| `MAX_RETRIES=3`, `BACKOFF_SECONDS=(0.5,1.0,2.0)` | main.py | Retry-Parameter als Konstanten |
| Request-ID | `generate_speech()` | `uuid.uuid4().hex[:8]`, wird an alle Logs und Worker durchgereicht |
| Request-Logging | `generate_speech()` | `[{rid}] POST ... voice=... format=... input='...'` — vollstaendiger Input |
| Worker-Retry | `process_chunk_worker()` | pro Chunk bis 3 Versuche, rotes Zwischen-Log mit Chunk-Index/Versuchszaehler, `await asyncio.sleep(backoff)`, nach letztem Versuch `raise` |
| FFmpeg-Fehler | `convert_audio_chunk()` | jetzt `_error()` statt `print` |
| prebuffer | `stream_tts_parallel()` | implementiert (12x `MP3_SILENCE_FRAME`, 20ms Abstand) — vorher tot |

### Verhaltensentscheidung (abweichend vom Plan)

Der Worker wirft jetzt im letzten Versuch, statt `b""` zu liefern. Der Plan
nannte das Risiko; unsere Tests zeigen: `asyncio.gather(*worker_tasks,
return_exceptions=True)` faengt die Exception sauber, der Consumer laeuft
weiter. Für ein komplettes Stream-Abbruch-Szenario gibt es noch keinen Test,
aber das aktuelle Verhalten ist besser als stilles Auslassen.

### Request-ID-Gruppierung

Alle Chunk-Zeilen tragen dieselbe `[request_id]`, dadurch sind parallele
Chunks eines Requests im Terminal eindeutig zuzuordnen (Ziel aus SillyTavern-
Debugging).

## Tests

```
pytest -m "not network" -q   ->  17 passed, 1 deselected
```

Neu: `test_worker_retries_after_chunk_error` (erster Versuch schlaegt fehl,
zweiter klappt; Backoff 0.5s genau einmal), `test_worker_raises_after_all_
retries_exhausted` (3 Versuche, dann raise). Beide mocken `asyncio.sleep`.

`test_prebuffer_flag_emits_silence_first` ist jetzt GRUEN — der ehemals
tote Parameter ist implementiert.

## Live-Verifizierung

Server gestartet, zwei Requests per curl:
```
2026-11-14 07:22:48.187 [e0579ced] POST /v1/audio/speech voice=de-DE-KatjaNeural format=mp3 input='Erster Satz. Zweiter Satz hier.'
2026-11-14 07:22:49.356 [fcf47a11] POST /v1/audio/speech voice=de-DE-KatjaNeural format=mp3 input='Hallo Welt'
```
Body-Check: prebuffer-Response beginnt mit dem Silence-Frame (`fffb10c4...`),
die Normale nicht. HTTP 200 bei beiden.

## Bewertung

Feature wie gefordert umgesetzt, inkl. Bonus: `prebuffer` (das schon seit
dem ersten Commit rot war) ist jetzt funktionsfaehig. Kern waechst von
256 auf **354 Code-Zeilen** (+98), davon gut ein Drittel Logging/Retry.

## Konsequenz

- pygount-Basis aktualisiert (siehe [[AGENTS/_Stand]]).
- [[PROJEKT/20261114_logging_retry_feature]] als umgesetzt markieren.
- Offener Punkt bleibt: `edgytts.py`-Duplikate und `audio_stream_engine()`
  sind weiter toter Code (TODO #3/#4).
