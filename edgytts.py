import asyncio
import re
from typing import AsyncGenerator, List

# --- 1. SPLIT-LOGIK ---
def split_text_hierarchical(text: str, max_chars: int = 300) -> List[str]:
    text = re.sub(r'\s+', ' ', text).strip()
    chunks = []

    while len(text) > max_chars:
        sub_text = text[:max_chars]
        sentence_matches = list(re.finditer(r'[\.\!\?]+(\s+|$)', sub_text))
        
        if sentence_matches:
            split_pos = sentence_matches[-1].end()
        else:
            last_space = sub_text.rfind(' ')
            if last_space != -1:
                split_pos = last_space + 1
            else:
                split_pos = max_chars

        chunk = text[:split_pos].strip()
        if chunk:
            chunks.append(chunk)
            
        text = text[split_pos:].strip()

    if text:
        chunks.append(text)

    return chunks


# --- 2. SILENCE FRAME (Valid MP3 Silence Header / ~26ms Stille) ---
MP3_SILENCE_FRAME = bytes([
    0xFF, 0xFB, 0x10, 0xC4, 0x00, 0x03, 0xC0, 0x00, 0x01, 0xA4, 0x00, 0x00, 0x00, 0x20, 0x00, 0x00,
    0x34, 0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
])


# --- 3. EDGE-TTS PIPE GENERATOR ---
async def generate_edge_tts_pipe(text_chunk: str, voice: str = "de-DE-KatjaNeural") -> AsyncGenerator[bytes, None]:
    """
    Startet den edge-tts CLI-Prozess und streamt die Ausgabe direkt über stdout.
    Befehl: edge-tts -t "TEXT" --voice VOICE
    """
    cmd = ["edge-tts", "-t", text_chunk, "--voice", voice]

    process = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE
    )

    while True:
        chunk = await process.stdout.read(4096)
        if not chunk:
            break
        yield chunk

    await process.wait()


# --- 4. BUFFERING & AUDIO STREAM ENGINE ---
async def audio_stream_engine(chunks: List[str]) -> AsyncGenerator[bytes, None]:
    """
    Streamt Stille, bis TTS-Daten bereitstehen, und schaltet dann nahtlos um.
    """
    print("[Engine] Initialisiere Audio-Stream... Sende Stille-Puffer.")
    
    # 1. Puffer-Phase: ~0.3 Sekunden Stille senden
    for _ in range(12):
        yield MP3_SILENCE_FRAME
        await asyncio.sleep(0.02)

    # 2. Generierung & Streaming
    for i, chunk in enumerate(chunks, 1):
        print(f"[Engine] Verarbeite Chunk {i}/{len(chunks)}: '{chunk[:25]}...'")
        
        has_received_data = False
        async for audio_bytes in generate_edge_tts_pipe(chunk):
            has_received_data = True
            yield audio_bytes

        if not has_received_data:
            yield MP3_SILENCE_FRAME


# --- 5. MAIN (Ausgabe an mpvnet) ---
async def main():
    sample_text = (
        "Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann."
        "Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann.""Das ist der erste Satz in unserem Testskript. Er dient dazu, das Satzende korrekt zu erkennen! "
        "Kann das System auch mit Fragezeichen umgehen? Ja, absolut. "
        "Jetzt kommt ein sehr langer Satz ohne Punkt, der zeigt, wie das Fallback auf Leerzeichen funktioniert, "
        "wenn das Zeichenlimit erreicht wird, bevor ein regulärer Satzabschluss gefunden werden kann."
    )

    chunks = split_text_hierarchical(sample_text, max_chars=120)
    print(f"Text in {len(chunks)} Chunks aufgeteilt.\n")

    # Aufruf mit 'mpvnet'
    mpv_cmd = ["mpvnet", "--no-video", "-"]
    
    try:
        player_process = await asyncio.create_subprocess_exec(
            *mpv_cmd,
            stdin=asyncio.subprocess.PIPE
        )
    except FileNotFoundError:
        print("[Fehler] 'mpvnet' wurde nicht im PATH gefunden. Versuche Fallback auf 'mpv'...")
        player_process = await asyncio.create_subprocess_exec(
            "mpv", "--no-video", "-",
            stdin=asyncio.subprocess.PIPE
        )

    # Audio in die Stdin-Pipe von mpvnet schreiben
    async for audio_chunk in audio_stream_engine(chunks):
        player_process.stdin.write(audio_chunk)
        await player_process.stdin.drain()

    player_process.stdin.close()
    await player_process.wait()
    print("\n[Fertig] Wiedergabe abgeschlossen.")


if __name__ == "__main__":
    asyncio.run(main())