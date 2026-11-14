---
datum: 2026-11-14
typ: wissen
quelle: cli
status: bestätigt
tags: [pygount, tooling, metriken]
---

# pygount — Wissensnotiz (Tool-Verhalten)

## Zweck

Zaehlung von LOC, Sprachverteilung und Code-/Kommentar-Anteilen. Im Projekt
`Z:\py\ttsopenai` als Standard-Metrik etabliert ([[AGENTS/_Stand]],
Metriken-Basis).

## Aufruf (Standardlauf)

```
.venv/Scripts/pygount.exe --format=summary \
  --folders-to-skip=".git,.venv,__pycache__,.pytest_cache" .
```

Nur Kern zaehlen:

```
.venv/Scripts/pygount.exe --suffix=py --format=summary \
  --folders-to-skip=".git,.venv,__pycache__,.pytest_cache" \
  main.py edgytts.py tests/test_tts.py
```

## Wichtige Verhaltensweisen (erwartetes Tool-Verhalten)

1. **`--folders-to-skip` ist Pflicht.** Ohne diese Liste krabbelt pygount durch
   `.git`, `.venv`, `node_modules` u.a. und dauert entsprechend lang.
   Default-Ausschluss ist nur `.?*`, `_svn`, `__pycache__` — also u.A. nicht
   `.git`/`.venv`.
2. **Markdown = 0 Code-Zeilen.** pygount klassifiziert Markdown komplett als
   Kommentar/Doku, nicht als Code. Erwartbar, kein Datenfehler.
3. **JSON wird konservativ gezaehlt** (186 "Code"-Zeilen fuer 5 .obsidian-
   Dateien, obwohl workspace.json allein 140 Zeilen hat). Fuer exakte
   JSON-Zaehlung lieber `wc -l`.
4. **`requirements.txt` = "Text only", 0 Code.** Trotzdem informativ: enthaelt
   die vollstaendige Dependency-Liste des Projekts.
5. **Leerzeilen landen in der "Comment"-Spalte.** Code + Comment ergibt nicht
   exakt LOC; Blank-Zeilen sind in einer eigenen Metrik nicht abgebildet.
6. **Installation im venv:** `pip install pygount` (Binaries unter
   `.venv/Scripts/pygount.exe`). Direkter Modulaufruf
   `.venv/Scripts/python.exe -m pygount` scheitert ("no module named
   pygount.__main__").

## Interpretation der Spalten

| Spalte | Bedeutung |
|--------|-----------|
| Language | erkannte Sprache bzw. Pseudo-Sprache (`__empty__`, `__binary__`, `__generated__`, `__duplicate__`) |
| Files | Anzahl Dateien dieser Sprache |
| Code | ausfuehrbare/declarative Zeilen |
| Comment | Kommentare und Dokuzeilen (inkl. Leerzeilen) |
| % | Anteil am jeweiligen Gesamtwert |

## Bewertung

pygount eignet sich gut fuer regelmaessige Größenmessung kleiner Repos, wenn
man die Ausschlussliste konsequent mitschickt. Fuer dieses Projekt liefert es
belastbare Vergleichswerte (Kern-Lauf), solange man die Kernel-Dateien
explizit benennt statt auf den Repo-weiten Scan zu vertrauen.

## Konsequenz

- Jeder Metrik-Lauf im Projekt: Kern-Befehl aus Abschnitt "Aufruf" verwenden,
  danach [[AGENTS/_Stand]] Metriken-Basis aktualisieren, falls sich die Zahl aendert.
