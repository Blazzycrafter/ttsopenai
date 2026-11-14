---
datum: 2026-11-14
typ: wissen
quelle: cli
status: bestätigt
tags: [windows, server-test, port-konflikt, taskkill, pkill]
---

# Windows-Server-Test: Prozess sauber beenden (Port-Konflikte vermeiden)

## Problem

Beim Testen von `main.py` (uvicorn auf 127.0.0.1:8001) bleibt der Server nach
dem Test haeufig als "Leiche" liegen. Der naechste Start scheitert dann mit:

```
ERROR: [Errno 10048] error while attempting to bind on address
('127.0.0.1', 8001): normalerweise darf jede socketadresse ... nur einmal
verwendet werden
```

## Ursache

`pkill -f "python main.py"` aus der MSYS/git-bash-Shell erreicht Windows-
Prozesse nicht zuverlaessig. Der Prozess laeuft weiter, blockiert den Port.

## Funktionierende Vorgehensweise

**1. Blockierer identifizieren:**

```bash
MSYS_NO_PATHCONV=1 netstat -ano -p TCP 2>/dev/null \
  | iconv -f CP850 -t UTF-8 2>/dev/null | grep ":8001"
```

Ausgabe enthaelt die PID in der letzten Spalte (z. B. `94508`).
Netstat liefert oft CP850-kodierte Umlaute ("ABHÖREN"), deshalb `iconv`.

**2. Pruefen, welcher Prozess es ist (nicht blind killen!):**

```bash
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter 'ProcessId=94508' | Select-Object ProcessId,Name,CommandLine | Format-List"
```

Erwartetes Ergebnis hier: `python.exe ... main.py` — also eindeutig der
eigene Testserver, kein Fremdprozess.

**3. Per PowerShell killen:**

```bash
powershell -NoProfile -Command "Stop-Process -Id 94508 -Force"
```

`taskkill //F //PID 94508` aus bash geht ebenfalls, PowerShell ist hier aber
direkter (keine doppelten Slashes noetig).

**4. Port-Freiheit verifizieren:**

```bash
.venv/Scripts/python.exe -c "
import socket
s=socket.socket()
try:
    s.bind(('127.0.0.1',8001)); print('Port 8001 ist FREI')
except OSError as e:
    print('Port 8001 blockiert:', e)
finally:
    s.close()
"
```

Erst wenn "FREI" kommt, neu starten.

## Wichtig: Vor dem Kill pruefen

Netstat zeigt viele PIDs — NICHT den erstbesten killen. Im konkreten Fall
(2026-11-14) war die PID 94508 korrekt, weil `Win32_Process.CommandLine`
explizit `main.py` zeigte. Ein anderer python-Prozess (Conda, IDE, Hintergrund-
Job) haette den gleichen Fehler verursachen koennen, darf aber nicht盲
abgeknipst werden.

## Bewertung

Merksatz: **Port blockiert -> netstat-PID holen -> CommandLine pruefen ->
PowerShell-Stop -> Bind-Test.** pkill/tasklist aus der bash-Shell sind fuer
Windows-Python-Prozesse unzuverlaessig bzw. zeigen CSV-Ausgaben an, die sich
schwer greppen lassen.

## Konsequenz

Bei jedem Server-Test in diesem Projekt nach dem Testlauf den Prozess per
expliziter PID beenden und den Port-Bind-Check machen, BEVOR ein neuer Start
versucht wird.

## Anhang: Befund zur Leiche vom 2026-11-14

- Blockierer: PID **94508**, `python.exe` (uv-Python 3.11), CommandLine
  `... python.exe main.py`, Startzeit 14.11.2026 07:22:45 — das war der
  Live-Test-Server aus der Logging/Retry-Verifikation.
- Ursache des Verbloc-Kens: `pkill -f "python main.py"` aus git-bash hat die
  Windows-PID nicht erreicht.
- Aufloesung: `Stop-Process -Id 94508 -Force` via PowerShell, danach
  Bind-Test: Port frei.
- Lehre: serverstarts im Hintergrund immer mit bekannter PID dokumentieren
  oder direkt mit `timeout`-Umgebung laufen lassen.
