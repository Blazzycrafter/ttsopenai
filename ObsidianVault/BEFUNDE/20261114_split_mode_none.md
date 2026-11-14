---
datum: 2026-11-14
typ: befund
quelle: code
status: bestaetigt
tags: [feature, split-mode-none, kein-splitting]
---

# Umsetzung: split_mode=none (kein Splitting)

## Ausgangslage

Neben `parallel` und `sequential` gab es keine Moeglichkeit, den Text
unzerschnitten weiterzureichen. Gefordert: `split_mode=none` ignoriert das
Splitting komplett und uebergibt den gesamten Text in einem Durchlauf.

## Vorgehen

Neue Funktion `stream_tts_whole()`, Routing erweitert, Test ergaenzt,
Live-Check.

## Ergebnis

### Code

```python
async def stream_tts_whole(text, voice, speed, prebuffer, audio_format, request_id):
    chunk = re.sub(r"\s+", " ", text).strip()   # nur Whitespace-Normierung
    if not chunk:
        return
    for attempt in range(1, MAX_RETRIES + 1):
        communicate = edge_tts.Communicate(chunk, voice, rate=rate_str)
        ...
```

- Eine Zeile Whitspace-Normalisierung, sonst unveraendert.
- Retry/Backoff/rotes Logging wie in allen anderen Modi.
- `prebuffer`-Frames bleiben moeglich.

Gueltige Werte jetzt: `parallel` | `sequential` | `none`.
Default weiterhin `parallel`.

### Live-Verifikation

```
[split_mode=none] -> HTTP 200, 63792 bytes, Log: "Modus: none (kein Splitting)"
[parallel, gleicher Text] -> HTTP 200, 63792 bytes
```

Beide Modi liefern identische Bytes (der getestete Text fiel in beiden
Faellen in einen einzigen Chunk).

Hinweis: MP3-Frame-Sync des EdgeTTS-Audios ist `fff3` (MPEG-2 Layer III),
nicht `fffb`. Fruehere Pruefungen, die nur `fffb` akzeptierten, waren zu
streng — Audio ist korrekt.

### Tests

```
pytest -m "not network" -q -> 42 passed, 1 deselected
```

Neu: `test_split_mode_none_sends_whole_text` — stellt sicher, dass genau
EIN Aufruf mit dem gesamten Text erfolgt.

### pygount

Kern 984 -> **1043 Code-Zeilen** (+59), davon main.py ~+40, tests ~+19.

## Bewertung

Wie gefordert umgesetzt. Der Modus ist nuetzlich, wenn der Client (z.B.
SillyTavern) bereits sauberen Text liefert und die eigene Chunkung des
Backends bevorzugt — oder bei sehr kurzen Texten, wo Splitting Overhead
ohne Nutzen waere.

Offen: Fuer den Chatterbox-Pfad gilt `split_mode` aktuell nicht (der Server
chunkt selbst, `stream_tts_chatterbox()` hat feste 400er-Zeilengroesse).
Wird separat verdrahtet, falls gewuenscht.

## Konsequenz

- Commit erstellt (ohne Push).
- [[AGENTS/_Stand]] aktualisiert.