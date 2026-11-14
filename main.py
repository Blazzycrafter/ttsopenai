import asyncio
import json
import os
import re
import subprocess
import uuid
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import edge_tts

app = FastAPI()

# --- Logging-Konstanten -----------------------------------------------------
RED = "\033[91m"
RESET = "\033[0m"
MAX_RETRIES = 3
BACKOFF_SECONDS = (0.5, 1.0, 2.0)

# Zulaessige Basis-Modelle (case-insensitive)
VALID_MODELS = {"edgetts", "all"}

# Provider-Praefixe fuer den Router-Modus (`provider:voice_id`)
PROVIDER_PREFIXES = {
    "etts": "edgetts",
    "edgetts": "edgetts",
    "cb": "chatterbox",
    "chatterbox": "chatterbox",
    # vorbereitet fuer spaetere Backends:
    # "qwen": "qwen",
    # "at": "azure",
}

# OpenAI-kompatible Modellliste fuer GET /v1/models
CHAT_MODEL_IDS = ["edgetts", "all"]

# ----------------------------------------------------------------------------
# Chatterbox-TTS-Server (https://github.com/devnen/Chatterbox-TTS-Server)
# Standard: Port 8000, /v1/audio/speech, voice = Dateiname unter voices/
# ----------------------------------------------------------------------------
CB_BASE_URL = os.environ.get("CB_BASE_URL", "http://127.0.0.1:8004")
CB_DEFAULT_VOICE = os.environ.get("CB_DEFAULT_VOICE", "default_sample.wav")
CB_TIMEOUT = float(os.environ.get("CB_TIMEOUT", "60"))


def _ts() -> str:
    """Zeitstempel im Format YYYY-MM-DD HH:MM:SS.mmm."""
    now = datetime.now()
    return now.strftime("%Y-%m-%d %H:%M:%S.") + f"{now.microsecond // 1000:03d}"


def _log(msg: str) -> None:
    print(f"{_ts()} {msg}", flush=True)


def _error(msg: str) -> None:
    print(f"{RED}{_ts()} {msg}{RESET}", flush=True)


class TTSRequest(BaseModel):
    input: str
    voice: str = "de-DE-KatjaNeural"
    model: str = "edgetts"
    speed: float = 1.0
    prebuffer: bool = False
    max_chars: int = 300
    max_workers: int = 10
    audio_format: str = "mp3"  # "ogg", "wav" oder "mp3"


# --- MODEL-CONFIG-PARSER ----------------------------------------------------
def resolve_voice(voice: str, model: str, request_id: str) -> str:
    """Loest einen Stimmnamen fuer den Router-Modus auf.

    Direktmodus (`model == "edgetts"`): Name bleibt unveraendert.
    Router-Modus (`model == "all"`): `provider:voice_id` -> voice_id; das
    Praefix muss in PROVIDER_PREFIXES bekannt sein.

    Rueckgabe: (provider_key, voice_id). Der Aufrufer entscheidet, ob der
    EdgeTTS-Pfad oder der Chatterbox-Pfad genutzt wird.
    """
    if model != "all":
        return ("edgetts", voice)

    if ":" not in voice:
        detail = (f"voice: im all-Modus wird 'provider:voice_id' erwartet, "
                  f"bekam {voice!r}")
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=422, detail=detail)

    prefix, _, voice_id = voice.partition(":")
    prefix = prefix.strip().lower()
    if not voice_id.strip():
        detail = f"voice: leerer voice_id nach Präfix {prefix!r}"
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=422, detail=detail)
    if prefix not in PROVIDER_PREFIXES:
        known = ", ".join(sorted(PROVIDER_PREFIXES))
        detail = (f"voice: unbekanntes Provider-Präfix {prefix!r} "
                  f"(bekannt: {known})")
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=422, detail=detail)

    return (PROVIDER_PREFIXES[prefix], voice_id)


def parse_model_config(model: str, request_defaults: dict, request_id: str) -> dict:
    """Wertet das `model`-Feld aus.

    Stufe 1: JSON-Konstrukt (`{`/`[`) -> dict parsen, Basis-Modell und
             Steuerparameter ueberschreiben die Request-Defaults.
    Stufe 2: reiner Modell-String -> case-insensitives Matching.
    Stufe 3: Fehler -> rotes _error() + HTTPException(422).

    Rueckgabe: effektive Konfiguration (dict).
    """
    config = dict(request_defaults)
    raw = (model or "").strip()

    # --- Stufe 1: JSON-Konstrukt -------------------------------------------
    if raw.startswith("{") or raw.startswith("["):
        try:
            parsed = json.loads(raw)
        except Exception as e:
            detail = f"model: ungueltiges JSON ({e})"
            _error(f"[{request_id}] {detail} | raw={raw[:200]}")
            raise HTTPException(status_code=422, detail=detail)

        if not isinstance(parsed, dict):
            detail = f"model: JSON muss ein Objekt sein, bekam {type(parsed).__name__}"
            _error(f"[{request_id}] {detail}")
            raise HTTPException(status_code=422, detail=detail)

        inner_model = str(parsed.get("model", "edgetts")).strip().lower()
        if inner_model not in VALID_MODELS:
            detail = (f"model: unbekanntes Modell {inner_model!r} "
                      f"(zulaessig: {', '.join(sorted(VALID_MODELS))})")
            _error(f"[{request_id}] {detail}")
            raise HTTPException(status_code=422, detail=detail)

        # Parameter-Overrides
        if "narrator_voice" in parsed:
            config["voice"] = str(parsed["narrator_voice"])
        if "audio_format" in parsed:
            fmt = str(parsed["audio_format"]).strip().lower()
            if fmt not in ("mp3", "ogg", "wav"):
                detail = f"model.audio_format: ungueltig {fmt!r} (mp3/ogg/wav)"
                _error(f"[{request_id}] {detail}")
                raise HTTPException(status_code=422, detail=detail)
            config["audio_format"] = fmt
        if "max_workers" in parsed:
            try:
                config["max_workers"] = int(parsed["max_workers"])
            except (TypeError, ValueError):
                detail = f"model.max_workers: kein int ({parsed['max_workers']!r})"
                _error(f"[{request_id}] {detail}")
                raise HTTPException(status_code=422, detail=detail)
        if "split_mode" in parsed:
            config["split_mode"] = str(parsed["split_mode"])

        config["_model"] = inner_model
        return config

    # --- Stufe 2: reiner Modell-String -------------------------------------
    lowered = raw.lower()
    if lowered not in VALID_MODELS:
        detail = (f"model: unbekannter Modellname {raw!r} "
                  f"(zulaessig: {', '.join(sorted(VALID_MODELS))})")
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=422, detail=detail)
    config["_model"] = lowered
    return config


# --- 1. HIERARCHICAL SPLIT --------------------------------------------------
def split_text_hierarchical(text: str, max_chars: int = 300) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    chunks = []
    while len(text) > max_chars:
        sub_text = text[:max_chars]
        sentence_matches = list(re.finditer(r"[\.\!\?]+(\s+|$)", sub_text))
        if sentence_matches:
            split_pos = sentence_matches[-1].end()
        else:
            last_space = sub_text.rfind(" ")
            split_pos = last_space + 1 if last_space != -1 else max_chars
        chunk = text[:split_pos].strip()
        if chunk:
            chunks.append(chunk)
        text = text[split_pos:].strip()
    if text:
        chunks.append(text)
    return chunks


# --- 2. TRANSKODIERUNG (MP3 -> OGG / WAV via FFmpeg) -------------------------
def convert_audio_chunk(mp3_bytes: bytes, target_format: str) -> bytes:
    """Konvertiert die von Edge-TTS gelieferten MP3-Bytes on-the-fly
    in OGG (Opus) oder WAV, falls gewünscht."""
    if not mp3_bytes:
        return b""

    if target_format == "mp3":
        return mp3_bytes

    format_params = {
        "ogg": ["-f", "mp3", "-i", "pipe:0", "-c:a", "libopus", "-b:a", "32k", "-f", "ogg", "pipe:1"],
        "wav": ["-f", "mp3", "-i", "pipe:0", "-c:a", "pcm_s16le", "-f", "wav", "pipe:1"]
    }

    if target_format not in format_params:
        return mp3_bytes

    try:
        process = subprocess.Popen(
            ["ffmpeg"] + format_params[target_format],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL
        )
        stdout_data, _ = process.communicate(input=mp3_bytes)
        return stdout_data if stdout_data else mp3_bytes
    except Exception as e:
        _error(f"FFmpeg Transcoding Fehler: {e}")
        return mp3_bytes


# --- 3. PARALLEL OUT-OF-ORDER GENERATOR & BUFFER ----------------------------
async def process_chunk_worker(index: int, chunk: str, voice: str, rate_str: str,
                               target_format: str, request_id: str,
                               audio_buffer: dict, buffer_cond: asyncio.Condition):
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            communicate = edge_tts.Communicate(chunk, voice, rate=rate_str)
            chunk_mp3 = bytearray()
            async for piece in communicate.stream():
                if piece["type"] == "audio":
                    chunk_mp3.extend(piece["data"])

            audio_data = await asyncio.to_thread(convert_audio_chunk, bytes(chunk_mp3), target_format)

            async with buffer_cond:
                audio_buffer[index] = audio_data
                buffer_cond.notify_all()
            return
        except Exception as e:
            msg = f"[{request_id}] Chunk {index} Versuch {attempt}/{MAX_RETRIES}: {e}"
            if attempt < MAX_RETRIES:
                wait = BACKOFF_SECONDS[attempt - 1]
                _error(f"{msg} — Retry in {wait:.1f}s")
                await asyncio.sleep(wait)
            else:
                _error(f"{msg} — endgültig fehlgeschlagen")
                raise


async def stream_tts_parallel(text: str, voice: str, speed: float, prebuffer: bool,
                              max_chars: int, max_workers: int, audio_format: str,
                              request_id: str):
    rate_str = f"{round((speed - 1.0) * 100):+d}%"

    # Optionaler Stille-Puffer vor dem ersten echten Chunk: der Player kann
    # so sein Audio-Geraet oeffnen, bevor TTS-Daten eintreffen (Anti-Dropout).
    if prebuffer:
        from edgytts import MP3_SILENCE_FRAME

        for _ in range(12):
            yield MP3_SILENCE_FRAME
            await asyncio.sleep(0.02)

    chunks = split_text_hierarchical(text, max_chars)
    total_chunks = len(chunks)

    if total_chunks == 0:
        return

    audio_buffer = {}
    buffer_cond = asyncio.Condition()
    semaphore = asyncio.Semaphore(max_workers)

    async def bounded_worker(idx, ch):
        async with semaphore:
            await process_chunk_worker(idx, ch, voice, rate_str, audio_format,
                                       request_id, audio_buffer, buffer_cond)

    worker_tasks = [
        asyncio.create_task(bounded_worker(i, chunk))
        for i, chunk in enumerate(chunks)
    ]

    # In-Order Consumer
    for current_index in range(total_chunks):
        async with buffer_cond:
            while current_index not in audio_buffer:
                await buffer_cond.wait()
            audio_data = audio_buffer.pop(current_index)

        if audio_data:
           yield audio_data

    await asyncio.gather(*worker_tasks, return_exceptions=True)


async def stream_tts_whole(text: str, voice: str, speed: float, prebuffer: bool,
                           audio_format: str, request_id: str):
    """split_mode=none: kein Splitting, der komplette Text geht in einen Durchlauf.

    Einziges Chunk = gesamter Input. Retry/Logging wie ueberall.
    """
    from edgytts import MP3_SILENCE_FRAME

    rate_str = f"{round((speed - 1.0) * 100):+d}%"

    if prebuffer:
        for _ in range(12):
            yield MP3_SILENCE_FRAME
            await asyncio.sleep(0.02)

    chunk = re.sub(r"\s+", " ", text).strip()
    if not chunk:
        return

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            communicate = edge_tts.Communicate(chunk, voice, rate=rate_str)
            chunk_mp3 = bytearray()
            async for piece in communicate.stream():
                if piece["type"] == "audio":
                    chunk_mp3.extend(piece["data"])
            audio_data = await asyncio.to_thread(
                convert_audio_chunk, bytes(chunk_mp3), audio_format)
            if audio_data:
                yield audio_data
            return
        except Exception as e:
            msg = (f"[{request_id}] chunk 0 Versuch "
                   f"{attempt}/{MAX_RETRIES}: {e}")
            if attempt < MAX_RETRIES:
                wait = BACKOFF_SECONDS[attempt - 1]
                _error(f"{msg} — Retry in {wait:.1f}s")
                await asyncio.sleep(wait)
            else:
                _error(f"{msg} — endgültig fehlgeschlagen")
                raise


async def _call_chatterbox(text: str, voice_id: str, response_format: str,
                           speed: float, seed: int | None,
                           request_id: str) -> bytes:
    """Ruf den Chatterbox-TTS-Server (devnen) auf und liefere Audio-Bytes.

    Nutzt die OpenAI-kompatible /v1/audio/speech-Schnittstelle des Servers.
    Bei Fehler: rotes Logging + raise.
    """
    import httpx

    payload = {
        "model": "edgetts",
        "input": text,
        "voice": voice_id or CB_DEFAULT_VOICE,
        "response_format": response_format if response_format in ("wav", "opus", "mp3") else "wav",
        "speed": speed,
    }
    if seed is not None:
        payload["seed"] = seed

    url = f"{CB_BASE_URL.rstrip('/')}/v1/audio/speech"
    try:
        async with httpx.AsyncClient(timeout=CB_TIMEOUT) as client:
            r = await client.post(url, json=payload)
    except Exception as e:
        _error(f"[{request_id}] chatterbox: Verbindung zu {url} fehlgeschlagen: {e}")
        raise

    if r.status_code != 200:
        detail = (f"chatterbox HTTP {r.status_code}: "
                  f"{r.text[:300] if r.text else '(kein Body)'}")
        _error(f"[{request_id}] {detail}")
        raise RuntimeError(detail)

    return r.content


async def _check_chatterbox_available(request_id: str, voice_id: str | None = None) -> None:
    """Preflight: Server erreichbar + (optional) Stimme vorhanden.

    Wird VOR dem StreamingResponse-Aufruf ausgeführt, damit ein klarer
    HTTP-Fehler (503/404) statt eines abgebrochenen Streams geliefert wird.
    Kriterium fuer die Erreichbarkeit ist eine erfolgreiche Verbindung —
    der HTTP-Status einzelner Hilfs-Endpoints darf variieren.
    """
    import httpx

    base = CB_BASE_URL.rstrip("/")

    # 1) Stimmenliste: prueft gleichzeitig Erreichbarkeit UND Voice-Existenz
    try:
        async with httpx.AsyncClient(timeout=min(CB_TIMEOUT, 10.0)) as client:
            r = await client.get(f"{base}/v1/audio/voices")
    except Exception as e:
        detail = (f"Chatterbox-Server unter {CB_BASE_URL} nicht erreichbar: "
                  f"{e}. Server gestartet?")
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=503, detail=detail)

    if r.status_code != 200:
        detail = (f"Chatterbox-Server antwortete HTTP {r.status_code} auf "
                  f"{base}/v1/audio/voices")
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=503, detail=detail)

    if voice_id is not None:
        try:
            data = r.json()
            voices = data.get("voices") or data.get("data") or []
            names = [v if isinstance(v, str) else (v.get("id") or v.get("name"))
                     for v in voices]
            wanted = voice_id or CB_DEFAULT_VOICE
            if wanted not in names:
                detail = (f"Stimme {wanted!r} nicht auf dem Chatterbox-Server "
                          f"(verfuegbar: {', '.join(str(n) for n in names[:10])}...)")
                _error(f"[{request_id}] {detail}")
                raise HTTPException(status_code=404, detail=detail)
        except HTTPException:
            raise
        except Exception as e:
            # Bei unklarformatierter Liste lieber durchlassen als blockieren
            _log(f"[{request_id}] chatterbox: voices-Liste nicht auswertbar: {e}")


async def stream_tts_chatterbox(text: str, voice_id: str, speed: float,
                                prebuffer: bool, audio_format: str,
                                request_id: str):
    """Chatterbox-Pfad: ruft den externen Server pro Textzeile auf.

    Der Chatterbox-Server chunkt selbst (chunk_size=120), wir schicken den
    Text einmalig durch und geben das Ergebnis zurueck. Retry/Logging wie
    im EdgeTTS-Pfad.
    """
    from edgytts import MP3_SILENCE_FRAME

    if prebuffer:
        for _ in range(12):
            yield MP3_SILENCE_FRAME
            await asyncio.sleep(0.02)

    chunks = split_text_hierarchical(text, 400)
    for idx, chunk in enumerate(chunks):
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                data = await _call_chatterbox(chunk, voice_id, audio_format,
                                              speed, None, request_id)
                if data:
                    yield data
                break
            except Exception as e:
                msg = (f"[{request_id}] chatterbox Chunk {idx} Versuch "
                       f"{attempt}/{MAX_RETRIES}: {e}")
                if attempt < MAX_RETRIES:
                    wait = BACKOFF_SECONDS[attempt - 1]
                    _error(f"{msg} — Retry in {wait:.1f}s")
                    await asyncio.sleep(wait)
                else:
                    _error(f"{msg} — endgültig fehlgeschlagen")
                    raise


async def stream_tts_sequential(text: str, voice: str, speed: float, prebuffer: bool,
                                max_chars: int, audio_format: str, request_id: str):
    """Sequentielle Variante (urspruengliche Logik aus der alten main.py).

    Abarbeitung strikt chunk fuer chunk: erst wenn Chunk N komplett fertig
    ist, beginnt N+1. Dafuer mit allen aktuellen Features ausgestattet:
    Zeitstempel-/Request-ID-Logging, rotes Fehlerlogging, Retry mit Backoff
    und optionalem Silence-Prebuffer.
    """
    from edgytts import MP3_SILENCE_FRAME

    rate_str = f"{round((speed - 1.0) * 100):+d}%"

    if prebuffer:
        for _ in range(12):
            yield MP3_SILENCE_FRAME
            await asyncio.sleep(0.02)

    chunks = split_text_hierarchical(text, max_chars)
    total = len(chunks)
    for idx, chunk in enumerate(chunks):
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                communicate = edge_tts.Communicate(chunk, voice, rate=rate_str)
                chunk_mp3 = bytearray()
                async for piece in communicate.stream():
                    if piece["type"] == "audio":
                        chunk_mp3.extend(piece["data"])
                audio_data = await asyncio.to_thread(
                    convert_audio_chunk, bytes(chunk_mp3), audio_format)
                if audio_data:
                    yield audio_data
                break
            except Exception as e:
                msg = (f"[{request_id}] Chunk {idx} Versuch "
                       f"{attempt}/{MAX_RETRIES}: {e}")
                if attempt < MAX_RETRIES:
                    wait = BACKOFF_SECONDS[attempt - 1]
                    _error(f"{msg} — Retry in {wait:.1f}s")
                    await asyncio.sleep(wait)
                else:
                    _error(f"{msg} — endgültig fehlgeschlagen")
                    raise


@app.post("/v1/audio/speech")
async def generate_speech(request: TTSRequest):
    request_id = uuid.uuid4().hex[:8]

    # Effektive Config aus model-Feld (JSON oder reiner String) ableiten
    defaults = {
        "voice": request.voice,
        "audio_format": request.audio_format,
        "max_workers": request.max_workers,
    }
    config = parse_model_config(request.model, defaults, request_id)

    # Router-Aufloesung: im all-Modus muss voice ein bekanntes Praefix haben
    provider_key, voice_id = resolve_voice(config["voice"], config["_model"], request_id)
    config["voice"] = voice_id

    _log(f"[{request_id}] POST /v1/audio/speech provider={provider_key} "
         f"voice={config['voice']} format={config['audio_format']} "
         f"input={request.input!r}")

    media_types = {
        "ogg": "audio/ogg",
        "wav": "audio/wav",
        "mp3": "audio/mpeg"
    }
    m_type = media_types.get(config["audio_format"], "audio/ogg")

    split_mode = str(config.get("split_mode", "parallel")).strip().lower()
    if split_mode not in ("parallel", "sequential", "none"):
        detail = (f"model.split_mode: ungueltig {split_mode!r} "
                  f"(zulaessig: parallel, sequential, none)")
        _error(f"[{request_id}] {detail}")
        raise HTTPException(status_code=422, detail=detail)

    # Chatterbox-Pfad: externer Server, Provider-Key != edgetts
    if provider_key == "chatterbox":
        _log(f"[{request_id}] Modus: chatterbox -> {CB_BASE_URL}")
        # Preflight vor dem Streaming, damit ein klarer Fehler statt
        # abgebrochenem Body geliefert wird.
        await _check_chatterbox_available(request_id, voice_id)
        stream = stream_tts_chatterbox(
            request.input,
            voice_id,
            request.speed,
            request.prebuffer,
            config["audio_format"],
            request_id,
        )
        return StreamingResponse(stream, media_type=m_type)

    if split_mode == "none":
        _log(f"[{request_id}] Modus: none (kein Splitting)")
        stream = stream_tts_whole(
            request.input,
            config["voice"],
            request.speed,
            request.prebuffer,
            config["audio_format"],
            request_id,
        )
        return StreamingResponse(stream, media_type=m_type)

    if split_mode == "sequential":
        _log(f"[{request_id}] Modus: sequential (alt)")
        stream = stream_tts_sequential(
            request.input,
            config["voice"],
            request.speed,
            request.prebuffer,
            request.max_chars,
            config["audio_format"],
            request_id,
        )
    else:
        stream = stream_tts_parallel(
            request.input,
            config["voice"],
            request.speed,
            request.prebuffer,
            request.max_chars,
            config["max_workers"],
            config["audio_format"],
            request_id,
        )

    return StreamingResponse(stream, media_type=m_type)


# --- 4. OPENAI-KOMPATIBLER CHAT-HELFER --------------------------------------
class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    model: str = "edgetts"
    messages: list[ChatMessage]
    stream: bool = False
    temperature: float | None = None
    max_tokens: int | None = None


def _last_user_message(messages: list[ChatMessage]) -> str:
    """Nur die allerletzte Nachricht mit role=='user' zaehlt.

    System-Prompts, Character-Cards und Verlauf werden bewusst ignoriert.
    """
    for msg in reversed(messages):
        if msg.role == "user":
            return (msg.content or "").strip()
    return ""


def _help_text() -> str:
    lines = [
        "Verfuegbare Befehle:",
        "",
        "help",
        "   Diese Uebersicht.",
        "",
        "voices:<provider> [filter]",
        "   Zeigt die Stimmen eines Providers. provider = etts|edgetts (all-Modus).",
        "   Optionaler Filter, z.B.: voices:edgetts de-DE",
        "",
        "model=<...> narrator=<provider:voice> format=<mp3|ogg|wav> workers=<int> split_mode=<...>",
        "   Baut daraus den fertigen JSON-Einzeiler fuer das model-Feld.",
        "",
        "Gueltige Modelle: edgetts, all",
        "Provider-Praefixe: " + ", ".join(f"{k}:" for k in sorted(PROVIDER_PREFIXES)),
        f"Chatterbox-Server: {CB_BASE_URL} (voices: cb:<dateiname>)",
        "JSON-Config-Felder: narrator_voice, audio_format, max_workers, split_mode",
    ]
    return "\n".join(lines)


async def _list_provider_voices(provider: str, flt: str = "") -> dict:
    """Holt die Stimmen fuer einen Provider.

    edge_tts.list_voices() ist eine Coroutine -> awaiten.
    """
    key = provider.strip().lower().rstrip(":")
    resolved = PROVIDER_PREFIXES.get(key)
    if resolved is None:
        return {
            "status": "nicht implementiert",
            "provider": provider,
            "detail": f"Provider {provider!r} ist noch nicht angebunden "
                      f"(bekannt: {', '.join(sorted(PROVIDER_PREFIXES))})",
        }
    if resolved == "chatterbox":
        try:
            import httpx

            url = f"{CB_BASE_URL.rstrip('/')}/v1/audio/voices"
            async with httpx.AsyncClient(timeout=CB_TIMEOUT) as client:
                r = await client.get(url)
            if r.status_code != 200:
                return {
                    "status": "fehler",
                    "provider": provider,
                    "detail": (f"Chatterbox-Server antwortete HTTP "
                               f"{r.status_code} auf {url}"),
                }
            data = r.json()
            # /v1/audio/voices kann Strings oder Objekte liefern
            raw_items = data.get("voices") or data.get("data") or []
            items = []
            for entry in raw_items:
                if isinstance(entry, str):
                    vid = entry
                else:
                    vid = (entry.get("id") or entry.get("name")
                           or entry.get("voice_id") or "")
                if not vid:
                    continue
                if flt and flt.lower() not in str(vid).lower():
                    continue
                items.append({"short_name": vid, "locale": "",
                              "gender": ""})
            names = [i["short_name"] for i in items]
            return {
                "status": "ok",
                "provider": provider,
                "count": len(items),
                "voices": items,
                "comma_list": ", ".join(names),
                "comma_list_prefixed": ", ".join(f"cb:{n}" for n in names),
                "hint": "Mit model=all Praefix nutzen: narrator=cb:<voice>",
            }
        except Exception as e:
            return {
                "status": "nicht erreichbar",
                "provider": provider,
                "detail": (f"Chatterbox-Server unter {CB_BASE_URL} nicht "
                           f"erreichbar: {e}. Server gestartet?"),
            }

    if resolved != "edgetts":
        return {
            "status": "nicht implementiert",
            "provider": provider,
            "detail": f"Provider {provider!r} ist vorbereitet, aber noch nicht aktiv.",
        }

    voices = await edge_tts.list_voices()
    items = []
    for v in voices:
        name = v.get("ShortName", "")
        if flt and flt.lower() not in name.lower():
            continue
        items.append({
            "short_name": name,
            "locale": v.get("Locale", ""),
            "gender": v.get("Gender", ""),
        })

    names = [i["short_name"] for i in items]
    prefixed = [f"etts:{n}" for n in names]

    return {
        "status": "ok",
        "provider": provider,
        "count": len(items),
        "voices": items,
        "comma_list": ", ".join(names),
        "comma_list_prefixed": ", ".join(prefixed),
        "hint": "Mit model=all Praefix nutzen: narrator=etts:<ShortName>",
    }


def _parse_kv_command(text: str) -> dict:
    """Parst Schlauel-Wert-Paare wie `model=all narrator=etts:de-... format=mp3`."""
    pairs = {}
    for tok in text.split():
        if "=" in tok:
            k, _, v = tok.partition("=")
            pairs[k.strip().lower()] = v.strip()
    return pairs


def _kv_to_json(pairs: dict, request_id: str) -> tuple[int, str, dict | None]:
    """Validiert ein Key-Value-Paar-Set und baut das model-JSON.

    Rueckgabe: (http_status, detail oder JSON-String, config-Dict oder None).
    """
    out: dict = {}

    model = pairs.get("model", "edgetts").strip().lower()
    if model not in VALID_MODELS:
        return (422, f"unbekanntes Modell {pairs.get('model')!r} "
                       f"(zulaessig: {', '.join(sorted(VALID_MODELS))})", None)
    out["model"] = model

    voice_raw = pairs.get("narrator") or pairs.get("narrator_voice")
    if voice_raw:
        if model == "all":
            try:
                resolve_voice(voice_raw, "all", request_id)
            except HTTPException as e:
                return (422, e.detail, None)
            out["narrator_voice"] = voice_raw  # mit Praefix, im TTS-Request aufloesen
        else:
            out["narrator_voice"] = voice_raw

    fmt = pairs.get("format") or pairs.get("audio_format")
    if fmt:
        fmt = fmt.strip().lower()
        if fmt not in ("mp3", "ogg", "wav"):
            return (422, f"ungueltiges format {fmt!r} (mp3/ogg/wav)", None)
        out["audio_format"] = fmt

    workers = pairs.get("workers") or pairs.get("max_workers")
    if workers:
        try:
            out["max_workers"] = int(workers)
        except ValueError:
            return (422, f"workers kein int ({workers!r})", None)

    sm = pairs.get("split_mode")
    if sm:
        out["split_mode"] = sm

    # split_mode wird im TTS-Endpoint validiert (parallel|sequential|none)
    return (200, json.dumps(out, ensure_ascii=False), out)


async def _handle_chat_text(text: str, request_id: str) -> str:
    """Fuehrt den letzten User-Text als Befehl aus, gibt Antworttext zurueck.

    async, weil _list_provider_voices() (httpx/edge_tts) ebenfalls async ist.
    """
    t = (text or "").strip()

    if not t:
        return "Leere Anfrage. Schreibe 'help' fuer die Befehlsliste."

    if t.lower() == "help":
        return _help_text()

    if t.lower().startswith("voices:"):
        rest = t[len("voices:"):].strip()
        parts = rest.split(maxsplit=1)
        provider = parts[0] if parts else ""
        flt = parts[1] if len(parts) > 1 else ""
        if not provider:
            return "Syntax: voices:<provider> [filter] — z.B. voices:edgetts de-DE"
        info = await _list_provider_voices(provider, flt)
        if info["status"] != "ok":
            return info["detail"]
        lines = [f"{info['count']} Stimmen bei Provider {provider!r}:"]
        for v in info["voices"]:
            lines.append(f"  {v['short_name']}  ({v['locale']}, {v['gender']})")
        lines.append("")
        lines.append("Kommagetrennt (Direktmodus):")
        lines.append(info["comma_list"])
        lines.append("")
        lines.append("Kommagetrennt (mit cb:-Praefix fuer model=all):")
        lines.append(info["comma_list_prefixed"])
        return "\n".join(lines)

    # Key-Value-Generator: enthaelt mindestens ein '=' und gueltige Schluessel
    pairs = _parse_kv_command(t)
    if any(k in pairs for k in ("model", "narrator", "narrator_voice",
                                "format", "audio_format", "workers",
                                "max_workers", "split_mode")):
        status, detail, cfg = _kv_to_json(pairs, request_id)
        if status != 200:
            _error(f"[{request_id}] chat kv: {detail}")
            return f"Fehler: {detail}"
        return ("fertiges model-JSON:\n\n```json\n"
                f"{detail}\n```\n\nIn das model-Feld des TTS-Requests kopieren.")

    return ("Unbekannter Befehl. 'help' zeigt die verfuegbaren Befehle.\n"
            "Beispiele:\n"
            "  voices:edgetts de-DE\n"
            "  model=all narrator=etts:de-DE-ConradNeural format=mp3 workers=4")


def _chat_response(payload: dict, model: str, content: str) -> dict:
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}",
        "object": "chat.completion",
        "created": int(datetime.now().timestamp()),
        "model": model,
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": content},
            "finish_reason": "stop",
        }],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


@app.get("/v1/models")
async def list_models():
    return {
        "object": "list",
        "data": [
            {"id": mid, "object": "model", "created": 0,
             "owned_by": "ttsopenai"}
            for mid in CHAT_MODEL_IDS
        ],
    }


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatRequest):
    request_id = uuid.uuid4().hex[:8]
    _log(f"[{request_id}] POST /v1/chat/completions model={request.model} "
         f"stream={request.stream} messages={len(request.messages)}")

    text = _last_user_message(request.messages)
    content = await _handle_chat_text(text, request_id)

    if request.stream:
        async def sse_gen():
            chunk_payload = _chat_response({}, request.model, content)
            chunk_payload["object"] = "chat.completion.chunk"
            for piece in [content[i:i + 40] for i in range(0, len(content), 40)] or [""]:
                delta = dict(chunk_payload)
                delta["choices"] = [{"index": 0,
                                     "delta": {"content": piece},
                                     "finish_reason": None}]
                yield f"data: {json.dumps(delta, ensure_ascii=False)}\n\n"
            final = dict(chunk_payload)
            final["choices"] = [{"index": 0, "delta": {},
                                 "finish_reason": "stop"}]
            yield f"data: {json.dumps(final, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(sse_gen(), media_type="text/event-stream")

    return _chat_response({}, request.model, content)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)
