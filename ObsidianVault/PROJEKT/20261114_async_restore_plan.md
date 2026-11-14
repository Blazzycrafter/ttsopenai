---
datum: 2026-11-14
typ: projekt
quelle: code
status: bestaetigt
tags: [refactoring, asynchronitaet, streaming, planung]
---

# Planung: Wiederherstellung der urspruenglichen Async-Logik aus old_main.py

## Ausgangslage

Gefordert war, `old_main.py` aus der Git-Historie zu holen
(`git show defc5f7~1:old_main.py`). Das ist **nicht moeglich**:

```
$ git log --all --oneline -- old_main.py
(leer — Datei war nie Teil eines Commits)

$ git show defc5f7~1:old_main.py
fatal: path 'old_main.py' does not exist in 'defc5f7~1'

$ git fsck --lost-found
(keine dangling Blobs)
```

Die Datei wurde am 2026-11-14 geloescht, bevor sie je committet wurde. Der
Inhalt ist aber nicht verloren: Er steht in
[[BEFUNDE/20261114_commit_review]] (Analyse + Kontext) und wurde in dieser
Session gelesen. Die Rekonstruktion unten basiert auf diesem Befund.

## Analyse der alten Logik (rekonstruiert)

Die alte Version arbeitete **sequentiell chunk fuer chunk** — ohne Worker-
Pool, ohne Semaphore, ohne Condition:

```python
async def stream_tts(text, voice, speed, prebuffer, max_chars):
    rate_str = f"{round((speed - 1.0) * 100):+d}%"

    if prebuffer:
        for _ in range(12):
            yield MP3_SILENCE_FRAME
            await asyncio.sleep(0.02)

    chunks = split_text_hierarchical(text, max_chars)
    for chunk in chunks:
        communicate = edge_tts.Communicate(chunk, voice, rate=rate_str)
        async for piece in communicate.stream():
            if piece["type"] == "audio":
                yield piece["data"]
```

### Vergleich alt vs. aktuell

| Aspekt | alt (`stream_tts`) | aktuell (`stream_tts_parallel` / `process_chunk_worker`) |
|--------|--------------------|---------------------------------------------------------|
| Reihenfolge | strikt sequentiell | parallel, per Condition wieder in Reihenfolge gebracht |
| Nebenlaeufigkeit | keine | Semaphor (max_workers) |
| Fehlerbehandlung | keine — Exception beendet den Stream | Retry (3x) + Backoff + rotes Logging + raise am Ende |
| prebuffer | ja (Silence-Frames) | ja (identisch uebernommen) |
| Geschwindigkeit bei langen Texten | langsam (Chunks warteneinander ab) | schnell (Blaetterung) |

### Kerngedanke der alten Logik

**Sicherstellung von Lesbarkeit:** erst wenn Chunk N komplett abgearbeitet
ist, beginnt Chunk N+1. Das macht das Streaming *vorhersagbar*, verhindert
aber parallele Nutzung der EdgeTTS-API.

## Integrationsplan

Die Aufgabe lautet "Asynchronitaets-Logik wiederherstellen UND neue Features
behalten" — das ist eine Schnittmenge, kein EITHER/OR. Konkret:

1. **`prebuffer`** bleibt wie es ist (wurde inzwischen korrekt implementiert,
   identisch zur alten Logik).
2. **Sequentielle Variante als Option** ergaenzen: `split_mode` (aus dem
   JSON-Config) wird tatsaechlich verdrahtet:
   - `split_mode: "parallel"` (Default, aktuelles Verhalten)
   - `split_mode: "sequential"` -> alte Logik aus `stream_tts` (als
     `stream_tts_sequential()` nachgebaut) unter Beibehaltung aller neuen
     Features (Request-ID, Logging, Retry, prebuffer, Router-Aufloesung).
3. **Retry/Logging/Router** gelten auch in der sequentiellen Variante:
   `process_chunk_worker()` ist bereits getrennt und kann von beiden Modis
   genutzt werden.

Damit haben wir:
- Die urspruengliche Async-Struktur (chunkweise Abarbeitung mit yield) —
  restauriert und wahlweise aktivierbar.
- Alle neuen Features — erhalten und im Parallelmodus weiter Default.

## Umsetzungsreihenfolge

1. [[BEFUNDE/20261114_old_main_reconstruction]]: Rekonstruktion der alten
   Funktion als `stream_tts_sequential()` (inkl. Retry + Logging).
2. `main.py`: `split_mode` aus Config auswerten, Modus waehlen.
3. Tests: sequentieller Modus (Chunk-Reihenfolge, Fehler-Retry),
   Parallelmodus weiter gruen.
4. pygount + Vault-Abschluss.

Stand: 2026-11-14