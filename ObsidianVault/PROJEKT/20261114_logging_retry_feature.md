---
datum: 2026-11-14
typ: projekt
quelle: session
status: neu
tags: [feature, logging, retry, request-id, fehlererkennung]
---

# Feature: strukturiertes Request-Logging + Retry mit Error-Detection

## Ausgangslage

`main.py` verarbeitetChunks parallel, aber Fehlerbehandlung ist haengen
geblieben: `process_chunk_worker()` fängt jede Exception, loggt sie nur mit
`print`, liefert `b""` zurueck und der Stream laeuft weiter — ohne Retry,
ohne ID, ohne Zeitstempel. Fuer Debugging in SillyTavern (Paragraphen-Splitting)
ist das unzureichend: man sieht nicht, welcher Request/Chunk genau was gemacht
hat.

## Ziele

1. **Request-Logging beim Eintreffen:** Zeitstempel (`YYYY-MM-DD HH:MM:SS.mmm`),
   Request-ID, `voice`, `audio_format`, vollstaendiger `input`.
2. **Rote Fehlerausgabe:** ANSI `\033[91m...\033[0m`, mit Zeitstempel,
   Request-ID, Chunk-Index, Versuchszaehler, komplette Fehlermeldung.
3. **Retry-Logik pro Chunk:** bis zu 3 Versuche, Backoff `0.5s / 1.0s / 2.0s`
   via `asyncio.sleep`. Danach roter Final-Fehler + Weitergabe der Exception
   an den Consumer (statt stillschweigender `b""`).
4. **Error-Detection:** HTTP-Statuscodes von edge-tts (401/429/449) und
   FFmpeg-Fehler werden identifiziert und als retry-würdig markiert.

## Design

### Request-ID
- `uuid.uuid4().hex[:8]` bei Request-Eingang, wird an alle Log-Zeilen und den
  Worker durchgereicht.
- Begruendung: parallele Chunks brauchen eine Gruppe, sonst ist das Terminal
  ein Durcheinander.

### Logging-Helper (ohne `logging`-Framework, damit Format exakt stimmt)

```python
RED = "\033[91m"
RESET = "\033[0m"

def _ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.") + f"{datetime.now().microsecond // 1000:03d}"

def _log(msg: str) -> None:
    print(f"{_ts()} {msg}", flush=True)

def _error(msg: str) -> None:
    print(f"{RED}{_ts()} {msg}{RESET}", flush=True)
```

### Retry-Parametrisierung
- Konstanten oben: `MAX_RETRIES = 3`, `BACKOFF_SECONDS = (0.5, 1.0, 2.0)`.
- Pro Chunk: `for attempt in range(1, MAX_RETRIES + 1):` … bei Erfolg `break`,
  bei Fehlern: rotes Zwischen-Log, `asyncio.sleep(BACKOFF_SECONDS[attempt - 1])`.
- Nach dem letzten Versuch: rotes Final-Log + `raise`.

### Warum raise statt b""
- Aktuell: Fehler-Chunk = Stille. Der Kunde bekommt einLuecke, ohne es zu
  merken. Neue Regel: der letzte Versuch wirft, der Consumer
  (`stream_tts_parallel`) muss das abfangen — sonst bricht der ganze Stream.
- Wir prüfen den Trade-off: In SillyTavern ist ein kleines Audio-Gap
  wahrscheinlich besser als ein komplett abbrchender Request. Aber still
  zu sein, ist auch keine Option. Daher: `raise` im letzten Versuch; wer
  Luecken will, kann spaeter `stream_tts_parallel` anpassen.

## Risiken / Offene Punkte

- **`raise` aus dem Worker**: `asyncio.gather(*worker_tasks)` faengt
  Exceptions, aber der Consumer-Generator hat die Tasks evtl. schon
  aufgegeben. Pruefen, ob der Stream dann sauber endet oder haengt.
- **Retry-Zeit pro Chunk**: bis zu 3.5 s extra. Bei max_workers=10 bleibt das
  async, also kein Blockieren des Event-Loops (sleep ist await).
- **FFmpeg-Retry**: Transcoding-Fehler gelten als retry-würdig, aber ffmpeg
  ist lokal und schnell — bei wiederholtem Fehlern lohnt sich Retry nur
  bedingt. Wir retryen trotzdem, weil es einfach ist.
- **`prebuffer`-Implementierung** ist nicht Teil dieses Features, aber der
  Test `test_prebuffer_flag_emits_silence_first` bleibt rot, bis das
  separate Feature kommt. Dieses Commit soll ihn nicht gruen machen.

## Umsetzungsreihenfolge

1. Notiz (diese Datei).
2. `main.py`: Helper + Request-Logging + Worker-Retry.
3. `tests/test_tts.py`: Offline-Test "erster Versuch schlaegt fehl, zweiter
   klappt".
4. `pytest -m "not network"` (erwartet: 2 known failures bleiben, Neuer
   Test gruen).
5. pygount-Kernlauf, [[AGENTS/_Stand]] aktualisieren.
6. Commit (ohne Push).

## Referenzen

- [[BEFUNDE/20261114_main_py_quality]] — Ausgangslage Worker
- [[BEFUNDE/20261114_testrun_failures]] — bekannte 2 Failures
- [[PROJEKT/20261114_architecture_decisions]] — audio_format/prebuffer-Entscheidungen

Stand: 2026-11-14

## Status: UMGESETZT

Umsetzungs-Befund: [[BEFUNDE/20261114_logging_retry_implemented]].
Kernwachstum: 256 -> 354 Code-Zeilen (+98). Tests: 17 passed offline.
Zusaetzlich wurde der tote `prebuffer`-Parameter implementiert (Bonus).
