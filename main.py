import asyncio
import re
import subprocess
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import edge_tts

app = FastAPI()


class TTSRequest(BaseModel):
    input: str
    voice: str = "de-DE-KatjaNeural"
    model: str = "tts-1"
    speed: float = 1.0
    prebuffer: bool = False
    max_chars: int = 300
    max_workers: int = 10
    audio_format: str = "ogg"  # "ogg", "wav" oder "mp3"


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

    # FFmpeg-Prozess im Hintergrund füttern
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
        print(f"FFmpeg Transcoding Fehler: {e}")
        return mp3_bytes


# --- 3. PARALLEL OUT-OF-ORDER GENERATOR & BUFFER ----------------------------
async def process_chunk_worker(index: int, chunk: str, voice: str, rate_str: str, target_format: str, audio_buffer: dict, buffer_cond: asyncio.Condition):
    try:
        communicate = edge_tts.Communicate(chunk, voice, rate=rate_str)
        chunk_mp3 = bytearray()
        async for piece in communicate.stream():
            if piece["type"] == "audio":
                chunk_mp3.extend(piece["data"])
        
        # In das gewünschte Zielformat transkodieren (kann asynchron oder im Threadpool laufen)
        audio_data = await asyncio.to_thread(convert_audio_chunk, bytes(chunk_mp3), target_format)

        async with buffer_cond:
            audio_buffer[index] = audio_data
            buffer_cond.notify_all()
    except Exception as e:
        print(f"Fehler bei Chunk {index}: {e}")
        async with buffer_cond:
            audio_buffer[index] = b""
            buffer_cond.notify_all()


async def stream_tts_parallel(text: str, voice: str, speed: float, prebuffer: bool, max_chars: int, max_workers: int, audio_format: str):
    rate_str = f"{round((speed - 1.0) * 100):+d}%"

    chunks = split_text_hierarchical(text, max_chars)
    total_chunks = len(chunks)
    
    if total_chunks == 0:
        return

    audio_buffer = {}
    buffer_cond = asyncio.Condition()
    semaphore = asyncio.Semaphore(max_workers)

    async def bounded_worker(idx, ch):
        async with semaphore:
            await process_chunk_worker(idx, ch, voice, rate_str, audio_format, audio_buffer, buffer_cond)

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
    # Dynamischer Media-Type je nach Format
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
        ),
        media_type=m_type,
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)