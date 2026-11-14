---
datum: 2026-11-14
typ: befund
quelle: cli
status: bestätigt
tags: [git, commit-review, staged-diff, secrets-check]
---

# Commit-Review vor dem Einchecken (2026-11-14)

## Ausgangslage

Vor dem Commit alle uncommitted Aenderungen inhaltlich pruefen: ist das
Rohmaterial sinnvoll, gibt es Schaden, was gehoert nicht ins Repo?

## Vorgehen

`git status`, `git diff -- main.py edgytts.py tests/test_tts.py README.md`,
`old_main.py` gelesen, Dateigroessen und `sample_text`-Laenge geprueft,
gegen Secrets gescannt.

## Ergebnis

### Remote & Kontext

- Origin: `git@github.com:Blazzycrafter/ttsopenai.git` (SSH), Branch `master`
  trackt `origin/master`, letzter Push 2026-08-02.
- gh CLI authentifiziert als `Blazzycrafter` (Scopes: admin:public_key, gist,
  read:org, repo). Git-Identity: Blazzycrafter / noreply-Adresse. Alles passt.
- Repo ist **privat** (`private=true`) — Unfallfreundlichkeit fuer nicht
  saubere Commits existiert, trotzdem Qualitaet anstreben.

### Diff analysiert

| Datei | Status | Beurteilung |
|-------|--------|-------------|
| `main.py` | +148/-12 | Substantielle Erweiterung: Split-Funktion, ffmpeg-Transcoding, parallele Worker, audio_format. Sauber formatiert. |
| `edgytts.py` | +43/-0 | Testskript (`sample_text`) um identische 4-Satz-Einheiten auf **5250 Zeichen** aufgeblaeht — reine Testdaten, kein Produktionscode. |
| `tests/test_tts.py` | +39/-0 | Zwei neue Tests (`test_split_path_is_used_and_lossless`, `test_prebuffer_flag_emits_silence_first`). Zweiter erwartet `prebuffer=True`-Verhalten, das der Code noch nicht implementiert. |
| `README.md` | +6/-0 | Abschnitt "Dokumentation & Wissensablage" ergaenzt — passt zum Vault-Aufbau. |

### old_main.py (untracked)

Enthaelt eine **fruehere Version von main.py**: split + prebuffer (implementiert!)
+ maximal 3 Felder. Keineffmpeg-Logik, keine Worker. Verdacht: Archivkopie aus
dem Refactoring. Vor dem Einchecken entscheiden, ob sie als Referenz erhalten
bleiben soll (siehe [[AGENTS/_Stand]] TODO #7).

### Secrets-Check

Gescannt auf password/secret/token/api-key/credential/BEGIN RSA. Treffer:
**keine**. `.obsidian/workspace.json` enthaelt nur UI-State, keine Credentials.

## Bewertung

- **Eincheckbar:** `main.py`, `edgytts.py`, `tests/test_tts.py`, `README.md`.
- **Pruefwuerdig:** `old_main.py` — entweder als Archiv erklaeren oder
  entfernen.
- **Nicht ins Repo:** nichts gefunden, ausser dass `pygount` in `.venv`
  installiert wurde, aber nicht in `requirements.txt` steht (die Datei listet
  alle transitiven Abhaengigkeiten, ein Eintrag hier waere inkonsistent).
- **Vault:** komplett committen — er fuehrt die Arbeitsanweisung mit sich,
  `.gitignore` laesst ihn durch, und die Dateien sind publik-sicher (keine
  Credentials, nur Projektnotizen).

## Konsequenz

Commit in zwei Teilen empfohlen:
1. Haupt-Commit: `main.py`, `edgytts.py`, `tests/test_tts.py`, `README.md`.
2. separater Commit: `AGENTS.md`, `ObsidianVault/` (Doku/Wissensbasierung).
3. `old_main.py` vorher manuell entscheiden.

## Umsetzung (2026-11-14)

- `old_main.py` entfernt — war eine fruehere main.py-Version mit bereits
  implementiertem `prebuffer`; Inhalt als Referenz hiermit erfasst.
- Commit `defc5f7`: Haupt-Commit (Code/Tests/README), 4 Dateien, +224/-12.
- Commit `da85917`: Vault + AGENTS.md, 13 Dateien, +964.
- Branch `master` steht **ahead 2**, Push ausdruecklich NICHT durchgefuehrt
  (Nutzer-Anweisung). Remote prueft via gh: privat, Identity passt,
  keine Credentials im Diff.
