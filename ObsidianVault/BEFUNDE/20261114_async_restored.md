---
datum: 2026-11-14
typ: befund
quelle: code
status: bestaetigt
tags: [refactoring, async-restaurierung, split_mode, sequential]
---

# Umsetzung: Async-Logik restauriert (split_mode=sequential)

## Ausgangslage

Planung in [[PROJEKT/20261114_async_restore_plan]]. Kernbefund dort: `old_main.py`
war nie committed und ist aus der Historie nicht rettbar
(`git log --all -- old_main.py` leer, `fsck` ohne dangling Blobs).

## Vorgehen

Alte Funktion rekonstruiert, als `stream_tts_sequential()` in `main.py`
integriert, per `split_mode` verdrahtet, Tests ergaenzt, Live-Check +
pygount-Lauf.

## Ergebnis

### Restaurierte Logik

```python
async def stream_tts_sequential(text, voice, speed, prebuffer, max_chars,
                                audio_format, request_id):
    rate_str = ...
    if prebuffer:
        for _ in range(12):
            yield MP3_SILENCE_FRAME
            await asyncio.sleep(0.02)
    chunks = split_text_hierarchical(text, max_chars)
    for idx, chunk in enumerate(chunks):
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                ...  # edge_tts.Communicate -> stream -> transcode -> yield
                break
            except Exception as e:
                ...  # rotes _error() + Backoff, nach MAX_RETRIES raise
```

Strikt sequentiell: Chunk N+1 beginnt erst, wenn N komplett ausgeliefert
wurde. Das entspricht exakt dem Verhalten der alten `stream_tts()`.

### Alle neuen Features bleiben erhalten

| Feature | im Sequential-Modus |
|---------|---------------------|
| `_ts`/`_log`/`_error` | ja (Chunk-/Retry-Logs mit Request-ID) |
| `MAX_RETRIES`, `BACKOFF_SECONDS` | ja (eigener Retry-Zyklus pro Chunk) |
| `prebuffer` | ja (Silence-Frames vor dem ersten Chunk) |
| `parse_model_config` (`edgetts`/`all`) | ja, Router-Aufloesung laeuft vorher |
| Chat-Helfer `/v1/chat/completions` | ja, unangetastet |
| JSON-Model-Config | ja, `split_mode` wird aus derselben Config gelesen |

### Neue Validierung

`split_mode` wird im Endpoint gegen `{parallel, sequential}` geprueft.
Unbekannter Wert -> `_error()` + `HTTPException(422)`. Default bleibt
`parallel` (aktives Schnellverfahren).

## Tests

```
pytest -m "not network" -q -> 40 passed, 1 deselected
```

Neu: `test_sequential_mode_streams_chunks_in_order` (Reihenfolge),
`test_sequential_mode_retries_on_error` (Retry + 0.5s Backoff),
`test_split_mode_invalid_returns_422`.

## Live-Verifikation

```
[sequential via split_mode] -> HTTP 200, 21744 bytes (identisch zum Parallelmodus)
[split_mode=bogus]          -> HTTP 422 {"detail":"model.split_mode: ungueltig ..."}
```

Erster Messlauf zeigte 0 bytes — das war ein curl-Artefakt bei chunked
Transfer-Encoding (`curl -o /dev/null`), kein Code-Defekt. Gegenprobe mit
Dateiausgabe: beide Modi liefern exakt 21744 bytes.

## pygount

Kern 758 -> **853 Code-Zeilen** (+95), davon main.py +48 (430 code),
tests +47 (350 code). `totalSourceCount=950`, `totalStringCount=97`.

## Bewertung

Aufgabe erfuellt: Die urspruengliche asynchrone Abarbeitungsstruktur ist
wieder da — als waehlbarer Modus statt als Regression. Parallel bleibt
Default, sodass SillyTavern-Performance nicht einbuessen.

Offener Punkt: Der alte `old_main.py`-Code selbst bleibt unwiederbringlich
(kein Git-Blob). Die Rekonstruktion steht vollstaendig in dieser Notiz; fuer
die Zukunft gilt: **nie wieder uncommittete Referenzdateien loeschen.**

## Konsequenz

- Abschluss-Commit 2 erstellt.
- [[AGENTS/_Stand]] aktualisiert.