"""Send every sample clip to a running llama-server and record what happens.

Start the server first, then run:  python scripts/feasibility.py
"""
import base64
import json
import time
import urllib.request
import wave
from pathlib import Path

URL = "http://127.0.0.1:8080/v1/chat/completions"
ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "docs" / "results" / "feasibility.json"


def transcribe(wav: bytes) -> dict:
    """Return the server's full JSON reply for one WAV file."""
    audio = {"data": base64.b64encode(wav).decode("ascii"), "format": "wav"}
    body = {
        "messages": [{"role": "user", "content": [{"type": "input_audio", "input_audio": audio}]}],
        "temperature": 0,        # always pick the most likely text
        "cache_prompt": False,   # do not reuse work, so timings are comparable
    }
    request = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)


def main() -> None:
    references = json.loads((ROOT / "samples" / "references.json").read_text(encoding="utf-8"))
    results = []
    for name, reference in references.items():
        path = ROOT / "samples" / name
        with wave.open(str(path)) as wav:
            audio_s = wav.getnframes() / wav.getframerate()
        began = time.perf_counter()
        message = transcribe(path.read_bytes())["choices"][0]["message"]
        took = time.perf_counter() - began
        results.append({
            "file": name, "audioSeconds": round(audio_s, 2), "seconds": round(took, 2),
            "rtf": round(took / audio_s, 3), "language": message.get("reasoning_content"),
            "text": message.get("content"), "reference": reference,
        })
        print(json.dumps(results[-1], ensure_ascii=False, indent=1), flush=True)
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
