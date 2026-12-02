"""Accuracy, latency, CPU and memory with ONE call at a time.

Run from the project folder:  .venv\\Scripts\\python scripts\\benchmark.py
It starts its own model server and backend, so stop other copies using ports 8081 / 8766.
"""
import asyncio
import json
import platform
import statistics
from pathlib import Path

import psutil

from client import run_call
from stack import WS_URL, ROOT, running_stack
from textmetrics import edit_distance, normalise

SAMPLES = ROOT / "samples"
RESULT = ROOT / "docs" / "results" / "benchmark.json"
LANGUAGES = {"en": "English (word error rate)", "zh": "Chinese (character error rate)",
             "id": "Indonesian (word error rate)"}


async def main() -> None:
    references = json.loads((SAMPLES / "references.json").read_text(encoding="utf-8"))
    clips = sorted(references)
    results = []
    with running_stack() as monitor:
        await run_call(WS_URL, SAMPLES / clips[0])        # warm-up call, not counted
        with monitor:
            for name in clips:
                call = await run_call(WS_URL, SAMPLES / name)
                language = name[:2]
                ref, hyp = normalise(references[name], language), normalise(call["text"], language)
                call.update(language=language, reference=references[name],
                            errors=edit_distance(ref, hyp), referenceLength=len(ref))
                results.append(call)
                print(f"{name:8} errors {call['errors']}/{len(ref)}  first {call['firstTextMs']} ms  "
                      f"tail {call['tailMs']} ms  {call['error'] or ''}", flush=True)
        resources = monitor.summary()

    summary = {}
    for language, label in LANGUAGES.items():
        rows = [r for r in results if r["language"] == language and not r["error"]]
        if not rows:
            continue
        finals = [ms for r in rows for ms in r["finalLatencyMs"]]
        summary[language] = {
            "label": label, "clips": len(rows),
            "errorRatePct": round(100 * sum(r["errors"] for r in rows)
                                  / sum(r["referenceLength"] for r in rows), 1),
            "firstTextMsMedian": round(statistics.median(r["firstTextMs"] for r in rows)),
            "tailMsMedian": round(statistics.median(r["tailMs"] for r in rows)),
            "tailMsMax": max(r["tailMs"] for r in rows),
            "finalLatencyMsMedian": round(statistics.median(finals)),
        }
    machine = {"cpu": platform.processor(), "logicalCores": psutil.cpu_count(),
               "physicalCores": psutil.cpu_count(logical=False),
               "ramGb": round(psutil.virtual_memory().total / 2**30, 1), "os": platform.platform()}
    RESULT.write_text(json.dumps({"machine": machine, "summary": summary,
                                  "resources": resources, "clips": results},
                                 ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"summary": summary, "resources": resources}, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
