import asyncio
import re
import subprocess
import uuid
from datetime import datetime

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import edge_tts

app = FastAPI()

# --- Logging-Konstanten -----------------------------------------------------
RED = "\033[91m"
RESET = "\033[0m"
MAX_RETRIES = 3
BACKOFF_SECONDS = (0.5, 1.0, 2.0)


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
    model: str = "tts-1"
    speed: float = 1.0
    prebuffer: bool = False
    max_chars: int = 300
    max_workers: int = 10
    audio_format: str = "mp3"  # "ogg", "wav" oder "mp3"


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


@app.post("/v1/audio/speech")
async def generate_speech(request: TTSRequest):
    request_id = uuid.uuid4().hex[:8]

    _log(f"[{request_id}] POST /v1/audio/speech voice={request.voice} "
         f"format={request.audio_format} input={request.input!r}")

    media_types = {
        "ogg": "audio/ogg",
        "wav": "audio/wav",
        "mp3": "audio/mpeg"
    }
    m_type = media_types.get(request.audio_format, "audio/ogg")

    return StreamingResponse(
        stream_tts_parallel(
            request.input,
            request.voice,
            request.speed,
            request.prebuffer,
            request.max_chars,
            request.max_workers,
            request.audio_format,
            request_id,
        ),
        media_type=m_type,
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)
