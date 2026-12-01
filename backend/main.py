"""Web server: one WebSocket connection is one call leg."""
import json
import logging
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles

from . import asr_client, audio, config

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
log = logging.getLogger("uvicorn.error")
app = FastAPI()


class CallError(Exception):
    """A problem we can explain to the user."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def parse_json(text: str | None) -> dict:
    try:
        data = json.loads(text or "")
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise CallError("bad_message", "expected a JSON object")
    return data


async def receive_audio(ws: WebSocket) -> bytes:
    """Collect binary chunks until the client says stop."""
    pcm = bytearray()          # belongs to this call only
    while True:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1006))
        chunk = message.get("bytes")
        if chunk is not None:
            pcm.extend(chunk)
            if len(pcm) > config.MAX_CALL_BYTES:
                raise CallError("too_long", f"call is longer than {config.MAX_CALL_SECONDS} s")
        elif parse_json(message.get("text")).get("type") == "stop":
            return bytes(pcm)


async def run_call(ws: WebSocket) -> None:
    start = parse_json((await ws.receive()).get("text"))
    if start.get("type") != "start":
        raise CallError("bad_message", "first message must be 'start'")
    problem = audio.check_format(start)
    if problem:
        raise CallError("bad_format", problem)
    await ws.send_json({"type": "ready"})

    pcm = await receive_audio(ws)
    if not pcm:
        raise CallError("no_audio", "no audio was received")

    began = time.perf_counter()
    try:
        language, text = await asr_client.transcribe(audio.pcm_to_wav(pcm))
    except Exception:
        log.exception("model call failed")      # full detail stays on the server
        raise CallError("model_error", "speech model failed")
    processing_ms = round((time.perf_counter() - began) * 1000)

    await ws.send_json(
        {"type": "final", "text": text, "language": language, "processingMs": processing_ms}
    )
    await ws.send_json({"type": "done"})


@app.websocket("/ws")
async def call_leg(ws: WebSocket) -> None:
    await ws.accept()
    try:
        try:
            await run_call(ws)
        except CallError as error:
            await ws.send_json({"type": "error", "code": error.code, "message": str(error)})
        await ws.close()
    except WebSocketDisconnect:
        log.info("client disconnected before the call finished")


# Mounted last, so that /ws is matched first.
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
