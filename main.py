import asyncio
from fastapi import FastAPI, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import edge_tts

app = FastAPI()

class TTSRequest(BaseModel):
    input: str
    voice: str = "de-DE-KatjaNeural"
    model: str = "tts-1"
    speed: float = 1.0

async def stream_tts(text: str, voice: str, speed: float):
    # Die übergebene Voice wird direkt an edge-tts weitergegeben (ohne Mapper)
    # Optional: Formatierung der Geschwindigkeit für edge-tts (+0%, -10%, etc.)
    rate_str = f"{round((speed - 1.0) * 100):+d}%"
    
    communicate = edge_tts.Communicate(text, voice, rate=rate_str)
    
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            yield chunk["data"]

@app.post("/v1/audio/speech")
async def generate_speech(request: TTSRequest):
    # Generierung direkt mit der angeforderten Stimme starten
    return StreamingResponse(
        stream_tts(request.input, request.voice, request.speed),
        media_type="audio/mpeg"
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8001)