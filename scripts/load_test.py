"""Run several call legs at the same time and watch latency, CPU and memory.

Run from the project folder:  .venv\\Scripts\\python scripts\\load_test.py [levels...]
Example:  scripts\\load_test.py 1 2 4 8
The test callers run on the same machine as the server, so they take a little CPU too.
"""
import asyncio
import json
import os
import sys

from client import run_call
from stack import WS_URL, ROOT, running_stack

SAMPLES = ROOT / "samples"
# Set RESULT_SUFFIX to keep the results of different settings in different files.
RESULT = ROOT / "docs" / "results" / f"load_test{os.environ.get('RESULT_SUFFIX', '')}.json"
CLIPS_PER_STREAM = 2         # each stream plays this many clips, one after another
STAGGER_SECONDS = 0.3        # callers do not all start in the same instant
STOP_WHEN_TAIL_P95_MS = 12000


def percentile(values: list, pct: int):
    values = sorted(values)
    return values[min(len(values) - 1, round(pct / 100 * (len(values) - 1)))] if values else None


async def one_stream(index: int, clips: list[str]) -> list[dict]:
    """One call leg: it plays a few clips in a row."""
    calls = []
    await asyncio.sleep(index * STAGGER_SECONDS)
    for k in range(CLIPS_PER_STREAM):
        name = clips[(index * CLIPS_PER_STREAM + k) % len(clips)]   # mixes the languages
        calls.append(await run_call(WS_URL, SAMPLES / name))
    return calls


async def main(levels: list[int]) -> None:
    # Every third clip, so English, Chinese and Indonesian are all included.
    clips = sorted(p.name for p in SAMPLES.glob("*.wav"))
    clips = clips[::3] + clips[1::3] + clips[2::3]
    report = []
    with running_stack() as monitor:
        await run_call(WS_URL, SAMPLES / clips[0])        # warm-up
        for streams in levels:
            with monitor:
                groups = await asyncio.gather(*(one_stream(i, clips) for i in range(streams)))
            calls = [c for group in groups for c in group]
            ok = [c for c in calls if not c["error"]]
            tails = [c["tailMs"] for c in ok]
            finals = [ms for c in ok for ms in c["finalLatencyMs"]]
            row = {
                "streams": streams, "calls": len(calls), "failedCalls": len(calls) - len(ok),
                "firstTextMsP50": percentile([c["firstTextMs"] for c in ok if c["firstTextMs"]], 50),
                "tailMsP50": percentile(tails, 50), "tailMsP95": percentile(tails, 95),
                "finalLatencyMsP95": percentile(finals, 95),
                **monitor.summary(),
            }
            report.append(row)
            print(json.dumps(row), flush=True)
            if (row["tailMsP95"] or 10**9) > STOP_WHEN_TAIL_P95_MS or row["failedCalls"]:
                print("Stopping: too slow or calls failed at this level.")
                break
    RESULT.write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(main([int(a) for a in sys.argv[1:]] or [1, 2, 3, 4, 6, 8]))
