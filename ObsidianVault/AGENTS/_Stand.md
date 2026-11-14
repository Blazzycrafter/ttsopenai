---
datum: 2026-11-14
typ: projekt
quelle: session
status: neu
tags: [meta, vault, struktur]
---

# _Stand — Leitdatei des Vaults

Zweck: alles Wissensvolle in 30 Sekunden aufnehmen. Detail steht in `BEFUNDE/`,
`WISSEN/` und `PROJEKT/`.

## Was das Projekt ist

OpenAI-kompatibler TTS-Proxy auf Basis Microsoft `edge-tts`, plus ein
Streaming-Playback-Experiment mit geringer Latenz.

- `main.py` (FastAPI, Port 8001): `POST /v1/audio/speech`, Felder
  `{input, voice, model, speed, prebuffer, max_chars, max_workers, audio_format}`.
  `audio_format` erlaubt `mp3`/`ogg`/`wav`; OGG/WAV wird per FFmpeg aus dem
  MP3 von edge-tts transkodiert. `model` wird nur für OpenAI-Kompatibilität
  akzeptiert und **ignoriert**. Default-Voice `de-DE-KatjaNeural`.
- `edgytts.py`: Eigenständige Async-Engine. Zerlegt Text hierarchisch
  (Satzgrenzen → Wortgrenzen → harter Cut), pumpt `edge-tts`-CLI-Ausgabe per
  Pipe in `mpvnet`/`mpv`. `MP3_SILENCE_FRAME` liefert valide MP3-Stille als
  Pre-Buffer gegen den initialen Audio-Dropout.

## Kritischer aktueller Befund

`main.py` weicht **semantisch** vom Stand ab, den die README beschreibt:
Die README nennt die reine Weitergabe von MP3 als `audio/mpeg`. Der Code hat
inzwischen ein paralleles Worker-Modell (`max_workers`, Semaphor,
`audio_buffer`, `asyncio.Condition`) und ein Transcoding zu OGG/WAV.

**Test-Lauf 2026-11-14: 2 failed / 14 passed.** Details in
[[BEFUNDE/20261114_testrun_failures]]:
- `test_prebuffer_flag_emits_silence_first` scheitert, weil `prebuffer`
  im Code nie ausgewertet wird (echter Defekt).
- `test_speech_streams_mp3` scheitert, weil Default `audio_format="ogg"`
  ist, der Test aber `audio/mpeg` erwartet.

→ Follow-up: Entscheiden, ob `audio_format` Default `ogg` bleibt oder zurück auf
`mp3`. Siehe [[PROJEKT/20261114_architecture_decisions]].

Weitere offene Punkte siehe unten.

## Offene TODOs (nach Priorität)

1. **Dokumentations-Drift klären:** README vs. `main.py` bezüglich
   `audio_format`/Transcoding (Default ist jetzt `ogg`, nicht `mp3`) —
   Test `test_speech_streams_mp3` schlägt deshalb fehl.
2. **`prebuffer`-Bug:** `test_prebuffer_flag_emits_silence_first` schlägt fehl,
   weil der Parameter nie ausgewertet wird. Entweder implementieren oder
   entfernen.
3. **Redundante Implementierung auflösen:** `split_text_hierarchical` existiert
   identisch in `main.py` und `edgytts.py`. → Befund liegt vor:
   [[BEFUNDE/20261114_main_py_quality]].
4. **Unbenutzter Code:** `audio_stream_engine()` in `edgytts.py` wird nirgends
   aufgerufen; `edgytts.py` selber ist keine Flask/FastAPI-App. Entscheiden:
   entfernen, dokumentieren oder verdrahten.
5. **Test-Lücke:** Der Offline-Test prüft `speed`-Mapping nur indirekt über
   `FakeCommunicate`. Ein direkter Test gegen `stream_tts_parallel()` fehlt.
6. **Empfindlichkeit `max_workers=10`:** Parallelität über dem
   Microsoft-Limit kann HTTP 401/449/429 auslösen — falls Nutzer das melden,
   Drosselung im Code einfügen (Retry/Backoff).
7. **`old_main.py`** entfernt (2026-11-14, nicht committed): war eine fruehere
   main.py-Version mit bereits implementiertem `prebuffer`. Inhalt und
   Kontext dokumentiert in [[BEFUNDE/20261114_commit_review]].

## Metriken-Basis (pygount, 2026-11-14, nach Async-Restaurierung)

- Kern (main.py + edgytts.py + tests/test_tts.py): **853 Python-Code-Zeilen**
  (+95 gegenueber Chat-Helfer-Stand), 132 doc / 306 empty. Dateizahl 3.
  (`totalSourceCount=950`, `totalStringCount=97`.)
- main.py: 430 code, tests/test_tts.py: 350 code, edgytts.py: 73 code.
- Gesamt-Repo ohne .venv/.git: 519 Code-Zeilen / 376 Doku-Zeilen ueber 18
  Dateien — Python 316 Code, JSON 186, YAML 12, INI 5.
- Vault (Markdown) = 197 Zeilen Doku.
- Details: [[BEFUNDE/20261114_pygount_loc]] (Ausgangswert),
  [[BEFUNDE/20261114_logging_retry_implemented]],
  [[BEFUNDE/20261114_model_config_parser]],
  [[BEFUNDE/20261114_provider_router]],
  [[BEFUNDE/20261114_chat_helper]],
  [[BEFUNDE/20261114_async_restored]].
- Wiederholen bei jeder inhaltlichen Aenderung mit
  `--suffix=py main.py edgytts.py tests/test_tts.py`, um Wachstum zu messen.

## Notiz-Register (alle Knoten im Graph)

Damit der Obsidian-Graph keine verwaisten Knoten hat, sind hier alle Notizen
ueber Wikilinks angebunden:

- [[AGENTS/_Stand]] (diese Datei)
- BEFUNDE: [[BEFUNDE/20261114_chat_helper]], [[BEFUNDE/20261114_commit_review]],
  [[BEFUNDE/20261114_logging_retry_implemented]],
  [[BEFUNDE/20261114_main_py_quality]],
  [[BEFUNDE/20261114_model_config_parser]],
  [[BEFUNDE/20261114_provider_router]],
  [[BEFUNDE/20261114_pygount_loc]],
  [[BEFUNDE/20261114_testrun_failures]],
  [[BEFUNDE/20261114_async_restored]],
  [[BEFUNDE/20261114_chatterbox_provider]],
  [[BEFUNDE/20261114_split_mode_none]]
- PROJEKT: [[PROJEKT/20261114_architecture_decisions]],
  [[PROJEKT/20261114_logging_retry_feature]],
  [[PROJEKT/20261114_model_config_parser]],
  [[PROJEKT/20261114_provider_router_chat_helper]],
  [[PROJEKT/20261114_async_restore_plan]]
- WISSEN: [[WISSEN/pygount_tooling]], [[WISSEN/windows_port_cleanup]]

## Ordner-Struktur (kurz)

```
ObsidianVault/
├── AGENTS.md            (Anweisung)
├── AGENTS/_Stand.md     (diese Datei)
├── BEFUNDE/             (konkrete Ergebnisse, Datum im Namen)
├── WISSEN/              (API-, Format-Wissen)
└── PROJEKT/             (Entscheidungen, Planung)
```

Stand der Struktur-Erstellung: 2026-11-14, initial aufgebaut.

Letzte Aktualisierung: 2026-11-14
