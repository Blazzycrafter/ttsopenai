---
datum: 2026-11-14
typ: befund
quelle: test
status: bestätigt
tags: [tests, prebuffer, audio_format, regression]
---

# Test-Lauf 2026-11-14: zwei Failures (ein echter Bug)

## Ausgangslage

Nach dem Vault-Aufbau die Tests als Basis-Check laufen lassen, um zu sehen,
ob der Code im Repo grün ist.

## Vorgehen

`.venv/Scripts/python.exe -m pytest -q` in `Z:\py\ttsopenai`.

## Ergebnis

```
FAILED tests/test_tts.py::test_speech_streams_mp3
        AssertionError: assert 'a...'   (Content-Type ist nicht audio/mpeg)
FAILED tests/test_tts.py::test_prebuffer_flag_emits_silence_first
        AssertionError: r.content.startswith(MP3_SILENCE_FRAME) == False
        tatsächlicher Body: b'\xff\xfbREALAUDIO'
2 failed, 14 passed
```

### Fehler 1: `test_prebuffer_flag_emits_silence_first` — echter Bug im Code

Der Test erwartet, dass bei `prebuffer: true` MP3-Stille vor dem echten Audio
eingeht. Der Code liefert nur `b'\xff\xfbREALAUDIO'` — also nichts vorne.
Ursache: `prebuffer` wird in `stream_tts_parallel()` nie ausgewertet
(`main.py:99-131`). Der Test beschreibt ein **nicht existierendes** Verhalten.

→ Offene Entscheidung A/B in [[PROJEKT/20261114_architecture_decisions]].
Sofort-Korrektur wäre: Parameter entweder implementieren oder entfernen.

### Fehler 2: `test_speech_streams_mp3` — Test vs. Default-Divergenz

Der Test postet ohne `audio_format` und behauptet `content-type == audio/mpeg`.
Default ist aber `audio_format="ogg"` (`main.py:20`), also kommt
`audio/ogg` zurück. Zwei Möglichkeiten:

1. Test anpassen: `"audio_format": "mp3"` mitsenden (Test ist dann korrekt,
   dokumentiert aber das Opt-in-Verhalten).
2. Default auf `mp3` ändern, dann stimmt auch die README wieder.

→ Gleiche Entscheidung wie in [[PROJEKT/20261114_architecture_decisions]]
(A).

## Bewertung

Ein echter Defekt (`prebuffer` tot) und eine Dokumentations-/Defaults-Drift.
Kein Datenverlust, kein Sicherheitsproblem. Beides vor dem nächsten
Refactoring klären.

## Konsequenz

- [[AGENTS/_Stand]] TODO #1/#3 aktualisiert.
- Empfehlung liegt: `mp3` als Default + `prebuffer` implementieren ODER entfernen.
