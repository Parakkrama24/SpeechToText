"""A fake phone caller: streams one WAV file to the backend at real-time speed."""
import asyncio
import json
import time
import wave

import websockets

CHUNK_SECONDS = 0.1
START = {"type": "start", "sampleRate": 16000, "channels": 1, "bitsPerSample": 16}


async def run_call(ws_url: str, wav_path: str, delay: float = 0.0) -> dict:
    """Play one file as one call leg and return what happened, with timings."""
    with wave.open(str(wav_path)) as wav:
        pcm = wav.readframes(wav.getnframes())
    chunk_bytes = int(16000 * 2 * CHUNK_SECONDS)
    audio_seconds = len(pcm) / 32000
    texts, partials, finals, error = [], 0, [], None
    first_text_s = done_s = None

    await asyncio.sleep(delay)
    try:
        async with websockets.connect(ws_url, max_size=None) as ws:
            await ws.send(json.dumps(START))
            began = time.perf_counter()

            async def send_audio():
                for number, at in enumerate(range(0, len(pcm), chunk_bytes), 1):
                    # Chunk n is due n * 100 ms after the start, like a live call.
                    await asyncio.sleep(max(0, began + number * CHUNK_SECONDS - time.perf_counter()))
                    await ws.send(pcm[at:at + chunk_bytes])
                await ws.send(json.dumps({"type": "stop"}))

            sender = asyncio.create_task(send_audio())
            async for raw in ws:
                message, now = json.loads(raw), time.perf_counter() - began
                if message["type"] == "partial":
                    partials += 1
                if message["type"] in ("partial", "final") and message["text"] and first_text_s is None:
                    first_text_s = now
                if message["type"] == "final":
                    texts.append(message["text"])
                    finals.append(message["latencyMs"])
                if message["type"] == "done":
                    done_s = now
                if message["type"] == "error":
                    error = message["message"]
            sender.cancel()
    except (OSError, websockets.WebSocketException) as problem:
        error = error or f"connection problem: {problem}"
    if done_s is None and error is None:
        error = "call ended without 'done'"

    return {
        "file": str(wav_path).replace("\\", "/").split("/")[-1],
        "audioSeconds": round(audio_seconds, 2),
        "text": " ".join(texts),
        "partials": partials,
        "firstTextMs": None if first_text_s is None else round(first_text_s * 1000),
        # Time from the last audio chunk until the transcript was complete.
        "tailMs": None if done_s is None else round((done_s - audio_seconds) * 1000),
        "finalLatencyMs": finals,       # from the server: last speech -> final text
        "error": error,
    }
