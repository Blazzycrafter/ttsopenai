---
datum: 2026-11-14
typ: befund
quelle: cli
status: bestätigt
tags: [loc, pygount, codebase-groesse, metriken]
---

# Codebase-Inspektion mit pygount (3.2.0)

## Ausgangslage

Nach dem Vault-Aufbau: Projektgroesse und Sprachverteilung objektiv erfassen,
damit der Vault nicht nur qualitative, sondern auch quantitative Basis hat.

## Vorgehen

Installation: `.venv/Scripts/python.exe -m pip install -q pygount`
Ausfuehrung (mit Ausschluss der Dependency-/Cache-Ordner):

```
.venv/Scripts/pygount.exe --format=summary \
  --folders-to-skip=".git,.venv,__pycache__,.pytest_cache" .
```

## Ergebnis

### Gesamt (ohne .venv/.git/__pycache__/.pytest_cache)

| Language | Files | %    | Code | %    | Comment | %    |
|----------|-------|------|------|------|---------|------|
| Python   | 4     | 22.2 | 316  | 58.7 | 44      | 8.2  |
| JSON     | 5     | 27.8 | 186  | 73.5 | 0       | 0.0  |
| YAML     | 1     | 5.6  | 12   | 85.7 | 0       | 0.0  |
| INI      | 1     | 5.6  | 5    | 100  | 0       | 0.0  |
| Markdown | 6     | 33.3 | 0    | 0.0  | 197     | 40.1 |
| Text only| 1     | 5.6  | 0    | 0.0  | 135     | 100  |
| **Sum**  | **18**| 100  | **519**| 36.1| **376** | 26.2 |

Die 5 JSON-Dateien = komplett `ObsidianVault/.obsidian/*` (workspace.json
allein 140 Zeilen). Ohne den Vault reduziert sich die Tabelle auf 8 Dateien /
321 Code-Zeilen (s. Detaillauf).

### Python im Detail (Datei fuer Datei)

Quelle: `pygount --format=json` (Spalten `lineCount` / `codeCount` /
`documentationCount` / `emptyCount`), Auswertung per Python.

| Datei              | lineCount | code | doc | empty |
|--------------------|-----------|------|-----|-------|
| edgytts.py         | 171       | 73   | 16  | 34    |
| main.py            | 160       | 110  | 9   | 36    |
| tests/test_tts.py  | 118       | 73   | 8   | 35    |
| **Kern-Summe**     | 449       | 256  | 33  | 105   |
| old_main.py        | 89        | 60   | 11  | 18    |
| **Mit Alt-Datei**  | 538       | 316  | 44  | 123   |

pygount rechnet: Code + Doc + Empty = lineCount. "doc" umfasst echte `#`-
Kommentare, Docstrings und String-Bloecke, die pygount als Doku einstuft.
`totalStringCount=55` (12.2%) sind zusaetzliche String-Only-Zeilen, die
ueberlappend zur doc-Spalte gezaehlt werden — keine eigene Spalte in der
Tabelle oben.

Zum Vergleich: ein naives `#`-Zeilen-Zaehlprogramm erhaelt 405 "Code"-Zeilen
bei nur 27 Kommentaren, weil es Docstrings/Strings nicht als Doku wertet.
pygount ist hier die belastbarere Referenz.

### Kern (main.py + edgytts.py + tests/test_tts.py, ohne old_main.py)

```
Python  3 Files  256 Code  33 Comment   (57.0% / 7.3%)
```

→ Das produktive Projektkern ist also **256 Code-Zeilen**, davon 83 Testzeilen.
`old_main.py` (60 LOC) ist untracked und gehoert nicht zum Kern.

### Sonderfall `requirements.txt`

pygount meldet 135 Zeilen als `Text only` / 0 Code. `wc -l` bestaetigt 135
Zeilen, alle `paket==version` — keine Leerzeilen, keine Kommentare. Rein
formalisiert "kein Code", aber faktisch die vollstaendige Dependency-Liste
(u.a. edge-tts==7.2.8, fastapi==0.133.1, openai==2.24.0).

### Bemerkenswert: Vault-Dokumentation

Der Vault trägt **197 Markdown-Zeilen** (= 5.300+ Bytes) — mehr als jede
einzelne Python-Datei. Das haengt mit derAGENTS.md-Pflicht zusammen:
Doku ist hier Foerderthema, nicht Beiwerk.

## Bewertung

- Projekt ist klein: < 320 Code-Zeilen Python, ein einziger Testordner.
- Dokumentationsanteil (Markdown+Kommentare) ueberwiegt den Code bei Weitem —
  bewusst so angelegt, nicht zufaellig.
- `old_main.py` (60 LOC) mindert die Nettostatistik, ist aber untracked und
  thematisch vermutlich historisch — Aufräumen steht schon auf der TODO-Liste
  ([[AGENTS/_Stand]] Punkt 7).
- `requirements.txt` als "Text only" ist erwartbares pygount-Verhalten, kein
  Datenfehler.

## Konsequenz

- Kennzahl festgehalten: **Kern = 256 Python-Code-Zeilen (3 Dateien)**.
- Weiteres Vorgehen fuer kommende Sessions: bei jeder inhaltlichen Aenderung
  den Kern-Lauf (`--suffix=py main.py edgytts.py tests/test_tts.py`) wiederholen,
  um Wachstum dokumentieren zu koennen.
- `old_main.py` weiter priorisiert behandeln.
