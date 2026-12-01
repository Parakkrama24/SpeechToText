"""The only place that talks to the speech model (llama-server)."""
import base64

import httpx

from . import config


async def transcribe(wav: bytes) -> tuple[str, str]:
    """Send one WAV to the model. Return (language, text).

    Raises httpx.HTTPError if the server is down, too slow or returns an error.
    """
    # JSON cannot carry raw bytes, so the audio is written as base64 text.
    audio = {"data": base64.b64encode(wav).decode("ascii"), "format": "wav"}
    body = {
        "messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": audio}]}],
        "temperature": 0,   # always pick the most likely text
    }
    # "await" lets the backend serve other calls while the model is working.
    async with httpx.AsyncClient(timeout=config.ASR_TIMEOUT_SECONDS) as client:
        response = await client.post(config.ASR_URL, json=body)
    response.raise_for_status()
    message = response.json()["choices"][0]["message"]
    # The detected language arrives separately, as "language English".
    language = (message.get("reasoning_content") or "").removeprefix("language ").strip()
    return language, (message.get("content") or "").strip()
