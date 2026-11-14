---
datum: 2026-11-14
typ: befund
quelle: code
status: bestätigt
tags: [codequalität, duplikation, prebuffer, transcoding]
---

# main.py Qualität & Divergenz zur README

## Ausgangslage

Erster Start des Projekts nach dem Vault-Aufbau: Code vs. README inhaltlich
abgleichen, um die Lernbasis sauber zu legen.

## Vorgehen

`README.md`, `main.py`, `edgytts.py`, `tests/test_tts.py`,
`.github/workflows/tests.yml` gelesen und verglichen.

## Ergebnis

1. **README ist bei einem Detail falsch:** Es steht, es ginge um MP3-Weitergabe
   mit `audio/mpeg`. `TTSRequest.audio_format` ist aber Default `"ogg"` und
   wird je nach Wert transkodiert (`media_types`-Dict in `generate_speech`).
   Für reine OpenAI-Kompatibilität (die README behauptet sie) wäre `mp3`
   der sicherere Default.
2. **Doppelte Implementierung:** `split_text_hierarchical` existiert
   wortgleich in `main.py:24` und `edgytts.py:6`.
3. **Totcode / toter Parameter:**
   - `prebuffer: bool = False` wird bei `stream_tts_parallel()` hingenommen,
     aber innerhalb nie ausgewertet → die Test-Erwartung
     (`test_prebuffer_flag_emits_silence_first`) prüft nur, ob Stille
     vorhanden ist; durch die unveränderte `False`-Semantik triggert das
     aktuell nichts — der Test beschreibt also ein Verhalten, das der Code
     nicht hat.
   - `audio_stream_engine()` (`edgytts.py:66`) ist intern referenziert, aber
     kein Import, kein Endpoint, keine CLI → toter Code.
4. **Strukturierung:** `main.py` verwendet drei großflächige
   Kommentarblöcke (`# --- 1. ...`, `# --- 2. ...`, `# --- 3. ...`), die als
   Inline-Doku fungieren. Inhalte teils redundant zum Code.
5. **Transcoding-Abhängigkeit:** `convert_audio_chunk` startet `ffmpeg`
   als Subprozess und fängt Fehler nur grob ab (`print` + Rückfall auf MP3).
   Bei `max_workers=10` können bis zu 10 ffmpeg-Instanzen gleichzeitig laufen.

## Bewertung

Das Projekt ist funktional, aber zwischen README und Code klafft eine Lücke,
und zwei Parameter sind entweder tot oder getestet-vermeintlich. Kein
Blocker, aber solide Aufräumarbeit für den nächsten Refactor.

## Konsequenz

- [[AGENTS/_Stand]] aktualisiert.
- [[PROJEKT/20261114_architecture_decisions]] enthält die Optionsliste für
  `audio_format`/Default und für `prebuffer`.
- Bei Gelegenheit: `split_text_hierarchical` nach `ttslib.py` auslagern und
  von beiden Modulen importieren.
