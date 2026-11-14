---
datum: 2026-11-14
typ: projekt
quelle: session
status: neu
tags: [feature, model-config, json-parser, validierung, http-exception]
---

# Feature: JSON-Config-Parser für das `model`-Feld

## Ausgangslage

`model` wird aktuell nur als String-Feld in `TTSRequest` akzeptiert und dann
komplett ignoriert. Fuer SillyTavern-kompatible Aufrufe ist das in Ordnung,
fuer eigene Steuerung aber unbrauchbar: man will Parameter (Stimme, Format,
Worker-Anzahl) im Request uebergeben koennen, ohne sie extra als Top-Level-
Felder zu deklarieren.

## Ziele

1. `model` bleibt im Schema ein **String** (Pydantic-kompatibel), kann aber
   zusaetzlich ein **JSON-Objekt** enthalten.
2. Zwei Basis-Modelle: `"tts-1"` (OpenAI-Kompatibilitaet) und `"edgetts"`
   (neu). Case-insensitive. Beide nutzen die bestehende edge-tts-Pipeline.
3. JSON-Config im `model`-Feld ersetzt/ergaenzt die Request-Defaults:
   `narrator_voice`, `audio_format`, `max_workers`, `split_mode`.
4. Fehler bei kaputten Daten -> rotes `_error()` + `HTTPException(422)`.

## Spezifikation `parse_model_config`

```
parse_model_config(model: str, request_defaults: dict, request_id: str) -> dict
```

Rückgabe: effektive Konfiguration (Defaults, ueberschrieben durch JSON-Werte).

### Stufe 1: JSON-Konstrukt erkennen

- Wenn `model.strip()` mit `{` oder `[` beginnt -> JSON-Parsing versuchen.
- `json.loads` schlaegt fehl -> `_error(...)` + `raise HTTPException(422,
  detail="model: ungueltiges JSON ...")`.
- Ergebnis muss ein `dict` sein; wenn es eine Liste ist -> 422.
- Inneres `"model"`-Feld (optional, Default `"edgetts"`): case-insensitives
  Matching gegen `{"tts-1", "edgetts"}`. Unbekannt -> 422.
- Parameter-Overrides aus dem Dict: `narrator_voice` -> `voice`,
  `audio_format`, `max_workers`, `split_mode`. Nur ueberschreiben, wenn der
  Schluessel vorhanden ist; Typkonflikte (z. B. `max_workers` kein int) -> 422.

### Stufe 2: Klassischer Modell-String

- Kein JSON (beginnt nicht mit `{`/`[`) -> case-insensitives Matching gegen
  `{"tts-1", "edgetts"}`. Unbekannt -> 422.

### Stufe 3: Fehlerbehandlung

- `_error(f"[{request_id}] model=... {grund}")` mit ANSI-Rot.
- `HTTPException(status_code=422, detail=grund)` an den Client.

## Design-Entscheidungen

- **Default `edgetts`:** Der Requests-Default `model="tts-1"` bleibt
  bestehen (SillyTavern erwartet das Feld moeglicherweise). Im Parser gilt
  `edgetts` als Default, wenn nichts angegeben ist. Beides duerfte
  funktionieren, weil beide zur selben Pipeline fuehren.
- **`split_mode`:** wird als String akzeptiert (z. B. `"sentence"` /
  `"none"`) aber noch nicht ausgewertet — hakt nur den Parameter ab. Wird in
  einem spaeteren Feature verdrahtet. Ist als Platzhalter dokumentiert.
- **`narrator_voice`:** Alias fuer `voice`; falls beides vorkommt, gewinnt
  `narrator_voice`.
- **Keine Engine-Umschaltung:** `tts-1` und `edgetts` führen aktuell beide
  zu edge-tts — die Validierung dient der Kompatibilitaet und zukuenftigen
  Erweiterung.

## Risiken

- **SillyTavern sendet `"tts-1"`** -> Stufe 2, alles wie bisher. Keine
  Regression erwartet.
- **`model` = leeres JSON-Objekt `{}`** -> gueltig, Default `edgetts`.
- **Request-ID im Fehlerlog:** vorhanden, das hilft beim Debugging.
- **`voice` via JSON ueberschreiben:** der Worker bekommt `voice` bereits
  durchgereicht; wir aendern nur den Request-Wert vor dem Stream-Aufruf.

## Umsetzungsreihenfolge

1. Diese Notiz.
2. `main.py`: `VALID_MODELS`, `parse_model_config()`, Einbindung in
   `generate_speech()`.
3. Tests: 4 Faelle (gueltiges JSON, reine Strings, kaputtes JSON, unbekannt).
4. `pytest -m "not network"` + pygount.
5. Commit (ohne Push).

Stand: 2026-11-14

## Status: UMGESETZT

Umsetzungs-Befund: `BEFUNDE/20261114_model_config_parser.md`.
Kernwachstum: 354 -> 469 Code-Zeilen (+115). Tests: 26 passed offline.
Live-Check bestaetigt JSON-Override und beide 422-Pfade.