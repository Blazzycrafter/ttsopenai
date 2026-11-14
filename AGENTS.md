# AGENTS.md — Arbeitsanweisung für dieses Projekt

Gilt für jeden Agenten, der in `Z:\py\ttsopenai` arbeitet: LLM-Agenten, Copilot,
Claude Code, Hermes, menschliche Mitstreiter. Vor jeder Session neu lesen.

---

## 1. Pflicht-Reihenfolge beim Start

1. **Diese Datei lesen** (`AGENTS.md`).
2. **`README.md` lesen** (Projektbeschreibung).
3. **`ObsidianVault/AGENTS/_Stand.md`** lesen — letzter Wissenstand + offene Punkte.
4. Code nur anfassen, nachdem 1–3 durch sind.

Keine Ausnahme. Wer ohne diesen Durchlauf editiert, produziert Dubletten und
Wissensverlust.

---

## 2. Der Obsidian-Vault ist das Gedächtnis

Der Vault liegt **im Projektordner**: `Z:\py\ttsopenai\ObsidianVault\`
(Eigenständiger Obsidian-Vault mit eigenem `.obsidian/` — nicht der zentrale
Vault unter `Z:\obsidian Vaults\`).

**Regel: Was im Kopf bleibt, ist weg.** Jede Erkenntnis, jeder Befund, jede
getroffene Entscheidung landet sofort als Markdown-Datei im Vault. Niemals nur
im Chat-Log, niemals nur mündlich.

### Ordnung „immer wieder zwischenschreiben"

- Zwischenstand **nicht** bis zum Session-Ende aufschieben.
- Nach jedem abgeschlossenen Untersuchungsschritt eine Notiz ergänzen.
- Nach jeder ändernden Edit: Befund anlegen/aktualisieren, dann `_Stand.md`
  aktualisieren.
- Lieber fünf kurze Notizen als eine am Ende.

Grund: Sessions brechen ab, Kontext kollabiert, Modelle vergessen. Der Vault
überlebt all das.

---

## 3. Ordnerstruktur

```
ObsidianVault/
├── AGENTS.md            ← diese Datei (Regeln, wird nie gelöscht)
├── AGENTS/
│   └── _Stand.md        ← LEITDATEI: letzter Wissenstand + Open TODOs
├── BEFUNDE/             ← konkrete Untersuchungsergebnisse, Fehler, Diagnosen
│   └── YYYYMMDD_thema.md ← ein Befund = eine Datei, Datum im Namen
├── WISSEN/              ← dauerhaftes Wissen: APIs, Formate, Verhaltensweisen
└── PROJEKT/             ← Planung, Architektur-Entscheidungen, ROADMAP
```

Namen im Vault:
- `YYYYMMDT_kurzer_titel.md` für Befunde (`BEFUNDE/`).
- `_` Präfix = Index-/Leitdateien, sortieren nach oben.
- Keine Leerzeichen, keine Umlaute, Bindestriche statt Unterstriche im Titel.

### Wikilink-Regel (verbindlich)

Verweise auf **andere Notizen im Vault** werden immer als echte Obsidian-
Wikilinks ohne `.md`-Endung geschrieben:

- Richtig: `[[BEFUNDE/20261114_model_config_parser]]`
- Falsch: `` `BEFUNDE/20261114_model_config_parser.md` `` oder reiner Pfad.

Gilt überall: in `_Stand.md`, unter `Referenzen`, im Fließtext und im
`Status`-Abschnitt. Backticks sind dem Code vorbehalten, nicht Dateireferenzen.

Jede neu angelegte Notiz in `BEFUNDE/`, `WISSEN/` oder `PROJEKT/` muss in
`[[AGENTS/_Stand]]` per Wikilink verlinkt werden, damit der Obsidian-Graph
keine verwaisten Knoten hat.

Ausnahme: Dateien außerhalb des Vaults (`README.md`, `main.py`,
`tests/test_tts.py`) bleiben in Backticks — sie gehören nicht in den Graph.

---

## 4. Was gehört wo?

| Inhalt | Ort |
|--------|-----|
| Konkreter Befund, Fehlerbild, Stacktrace-Interpretation, Messergebnis | `BEFUNDE/` |
| API-Referenz-Wissen, Dateiformat-Fakten, Bibliotheks-Verhalten | `WISSEN/` |
| Architektur-Entscheid, Trade-off-Abwägung, nächste Schritte | `PROJEKT/` |
| „Was steht schon drauf / was ist offen" | `AGENTS/_Stand.md` |

`_Stand.md` ist die **einzige** Stelle, an der es erlaubt ist, Wissen
komprimiert zu halten. Sie darf nur Zeilen enthalten, die auch irgendwo
detailliert belegt sind (oder ausdrücklich als offene Frage markiert sind).

---

## 5. Notiz-Format (feste Vorlage)

Jede Notiz im Vault trägt am Anfang:

```markdown
---
datum: YYYY-MM-DD
typ: befund | wissen | projekt
quelle: code | test | web | cli | session
status: neu | bestätigt | überholt
tags: []
---

# Titel

## Ausgangslage
(was war die Frage / was wollte ich wissen)

## Vorgehen
(konkrete Befehle, Dateien, Tools)

## Ergebnis
(Fakten, Zahlen, Zitate — ungefiltert)

## Bewertung
(interpretiert, was bedeutet das)

## Konsequenz
(was ich daraus tue / was ich anfasse)
```

Nicht jede Rubrik muss gefüllt sein, aber die Reihenfolge ist fest. Ohne
`Ergebnis`-Abschnitt ist es kein Befund, sondern ein Gedanke — und Gedanken
gehören nach `PROJEKT/`.

---

## 6. Verhaltensregeln für den Agenten

- **Belegen statt behaupten.** Jede Aussage über Verhalten braucht
  Tool-Output (Terminal, Test, Web-Call) im `Ergebnis`-Teil.
- **Kleine Edits, schnelles Feedback.** Nach jedem Edit Tests laufen lassen,
  danach Befund schreiben.
- **Code-Konventionen beachten:** `pytest.ini` setzt `pythonpath=.`,
  Marker `network` ist für CI gedacht → offline getestet mit
  `pytest -m "not network"`. Das ist der Standard-Check vor jedem Commit.
- **Keine Kommentare löschen**, die keinen Mehrwert haben. Aber die drei
  großflächigen Kommentarblöcke in `main.py` können beim Refaktorieren
  zur Markdown-Doku wandern (siehe `BEFUNDE/20261114_main_py_quality.md`).
- **Vorsicht mit refactorings**, die `edgytts.py` betreffen: dort sind
  redundante Duplikate (`split_text_hierarchical` in beiden Dateien) und ein
  unbenutzter `audio_stream_engine` — das ist eine bekannte Schuhszene, siehe
  `_Stand.md`.

---

## 7. Quellen-Hygiene

- `WISSEN/` darf nur Fakten enthalten, die **reproduzierbar** sind (ein Befehl,
  ein Minimalbeispiel, ein Test).
- Web-Quellen: URL + Abrufdatum im Frontmatter (`quelle: web`, plus Feld
  `url:`). Andernfalls gilt die Notiz als ungeprüft.
- Unsicherheiten explizit markieren (`status: neu`), statt stillschweigend als
  bestätigt zu formulieren.

---

## 8. Abschluss einer Session

Vor dem Beenden:
1. Offene Punkte aus `_Stand.md` gegen die tatsächlich erledigten Arbeiten
   abgleichen.
2. Neue Open TODOs niederschreiben.
3. Wenn neue Dinge dazugekommen sind: `BEFUNDE/` oder `WISSEN/` auffrischen.

Wer sich weigert, das zu tun, hat die Session nicht beendet — nur abgebrochen.

---

Letzte Aktualisierung dieser Anweisung: 2026-11-14

---

## 9. Code-Inspektion mit pygount (Pflicht-Metrik)

Bei jeder inhaltlichen Code-Aenderung — nicht erst am Projektende — wird der
Kern gezaehlt und ins Vault geschrieben:

```bash
.venv/Scripts/pygount.exe --suffix=py --format=summary \
  --folders-to-skip=".git,.venv,__pycache__,.pytest_cache" \
  main.py edgytts.py tests/test_tts.py
```

Ergebnis in `BEFUNDE/<datum>_pygount_loc.md` notieren und die
Metriken-Basis in `AGENTS/_Stand.md` aktualisieren, falls sich Zahlen aendern.
Tool-Verhalten und Fallstricke stehen in `WISSEN/pygount_tooling.md`.

Referenzwert 2026-11-14: Kern = **256 Code-Zeilen** / 3 Dateien.

