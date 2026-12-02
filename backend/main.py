"""Web server: one WebSocket connection is one call leg.

Each call runs two tasks at the same time:
  receive_audio  takes chunks from the browser and splits them into phrases
  decode_audio   sends phrases to the model and returns text
So audio keeps arriving while the model is busy.
"""
import asyncio
import json
import logging
import time
from collections import deque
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


class Call:
    """State of one call leg, shared by its two tasks."""

    def __init__(self):
        self.segmenter = audio.Segmenter()
        self.finished = deque()          # complete phrases waiting for the model
        self.wake = asyncio.Event()      # tells the decoder there may be work
        self.stopped = False             # the client has sent all its audio
        self.received_bytes = 0
        self.first_speech_at = None
        self.first_text_ms = None        # first speech -> first text


def elapsed_ms(since: float) -> int:
    return round((time.perf_counter() - since) * 1000)


def parse_json(text: str | None) -> dict:
    try:
        data = json.loads(text or "")
    except json.JSONDecodeError:
        data = None
    if not isinstance(data, dict):
        raise CallError("bad_message", "expected a JSON object")
    return data


async def receive_audio(ws: WebSocket, call: Call) -> None:
    """Take binary chunks until the client says stop."""
    while True:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1006))
        chunk = message.get("bytes")
        if chunk is None:
            if parse_json(message.get("text")).get("type") == "stop":
                break
            continue

        if len(chunk) % 2:
            raise CallError("bad_chunk", "a chunk must contain whole 16-bit samples")
        call.received_bytes += len(chunk)
        if call.received_bytes > config.MAX_CALL_BYTES:
            raise CallError("too_long", f"call is longer than {config.MAX_CALL_SECONDS} s")

        phrase = call.segmenter.add(chunk, time.perf_counter())
        if phrase:
            call.finished.append(phrase)
        if call.first_speech_at is None and call.segmenter.current.speech_chunks:
            call.first_speech_at = call.segmenter.current.last_speech_at
        call.wake.set()

    phrase = call.segmenter.close()      # whatever is left is the last phrase
    if phrase:
        call.finished.append(phrase)
    call.stopped = True
    call.wake.set()
    if not call.received_bytes:
        raise CallError("no_audio", "no audio was received")


async def decode(pcm: bytes) -> tuple[str, str, int]:
    """Return (language, text, processing time in ms)."""
    began = time.perf_counter()
    try:
        language, text = await asr_client.transcribe(audio.pcm_to_wav(pcm))
    except Exception:
        log.exception("model call failed")      # full detail stays on the server
        raise CallError("model_error", "speech model failed")
    took = elapsed_ms(began)
    log.info("model: %.1f s of audio took %d ms", len(pcm) / config.BYTES_PER_SECOND, took)
    return language, text, took


async def send_text(ws: WebSocket, call: Call, kind: str, number: int,
                    result: tuple[str, str, int], **extra) -> None:
    language, text, processing_ms = result
    if call.first_text_ms is None and text and call.first_speech_at is not None:
        call.first_text_ms = elapsed_ms(call.first_speech_at)
    await ws.send_json({
        "type": kind, "phrase": number, "text": text, "language": language,
        "processingMs": processing_ms, "firstTextMs": call.first_text_ms, **extra,
    })


async def wait_or_abandon(call: Call, request: asyncio.Task):
    """Wait for a partial result, but give up if a final result becomes due.

    A final result must not queue behind a partial that is still running,
    because the partial is out of date as soon as the phrase has ended.
    Returns the result, or None if the request was abandoned.
    """
    while not request.done():
        if call.finished or call.stopped:
            request.cancel()                       # also closes the HTTP request
            await asyncio.gather(request, return_exceptions=True)
            return None
        call.wake.clear()
        waiter = asyncio.create_task(call.wake.wait())   # set by every new chunk
        await asyncio.wait({request, waiter}, return_when=asyncio.FIRST_COMPLETED)
        waiter.cancel()
    return request.result()                        # re-raises a model error, if any


async def decode_audio(ws: WebSocket, call: Call) -> None:
    """One model request at a time per call. Finished phrases go first."""
    while True:
        if call.finished:
            phrase = call.finished.popleft()
            result = await decode(bytes(phrase.pcm))
            # Latency counts from the last speech, so it includes the pause wait.
            await send_text(ws, call, "final", phrase.number, result,
                            latencyMs=elapsed_ms(phrase.last_speech_at))
        elif call.stopped:
            return
        elif call.segmenter.partial_due():
            # If the model is slow, more audio piles up and we simply send
            # fewer partials. Finals are never skipped.
            phrase = call.segmenter.current
            phrase.partial_bytes = len(phrase.pcm)
            request = asyncio.create_task(decode(bytes(phrase.pcm)))   # a copy of the audio so far
            result = await wait_or_abandon(call, request)
            if result and phrase is call.segmenter.current:   # else the final replaces it
                await send_text(ws, call, "partial", phrase.number, result)
        else:
            await call.wake.wait()
            call.wake.clear()


async def run_call(ws: WebSocket) -> None:
    start = parse_json((await ws.receive()).get("text"))
    if start.get("type") != "start":
        raise CallError("bad_message", "first message must be 'start'")
    problem = audio.check_format(start)
    if problem:
        raise CallError("bad_format", problem)
    await ws.send_json({"type": "ready"})

    call = Call()
    tasks = [
        asyncio.create_task(receive_audio(ws, call)),
        asyncio.create_task(decode_audio(ws, call)),
    ]
    try:
        # Wait for both to finish, but stop at once if either one fails.
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_EXCEPTION)
        for task in done:
            task.result()                # re-raises the task's error, if any
    finally:
        for task in tasks:
            task.cancel()                # no work is left running after a call
        await asyncio.gather(*tasks, return_exceptions=True)

    await ws.send_json({
        "type": "done",
        "audioSeconds": round(call.received_bytes / config.BYTES_PER_SECOND, 2),
        "firstTextMs": call.first_text_ms,
    })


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
