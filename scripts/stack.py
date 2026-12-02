"""Start the model server and the backend for a test, and measure their resources."""
import subprocess
import sys
import threading
import time
import urllib.request
from contextlib import contextmanager
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
LLAMA_PORT, BACKEND_PORT = 8081, 8766      # not the ports you use by hand
WS_URL = f"ws://127.0.0.1:{BACKEND_PORT}/ws"


def wait_until_ready(url: str, seconds: int = 120) -> None:
    for _ in range(seconds * 2):
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError(f"{url} did not start in {seconds} s")


def memory_mb(process: psutil.Process) -> float:
    """Memory of a process and its children (on Windows a venv python starts a child)."""
    try:
        everyone = [process, *process.children(recursive=True)]
        return sum(p.memory_info().rss for p in everyone) / 2**20
    except psutil.NoSuchProcess:
        return 0.0


class Monitor:
    """Samples CPU and memory twice a second in a background thread."""

    def __init__(self, llama: psutil.Process, backend: psutil.Process):
        self.llama, self.backend = llama, backend
        self.samples, self._running = [], False
        self.cores = psutil.cpu_count(logical=True)

    def _loop(self):
        while self._running:
            time.sleep(0.5)
            self.samples.append({
                "systemCpu": psutil.cpu_percent(),
                # A process can use several cores, so divide by the core count
                # to express it as a share of the whole machine.
                "llamaCpu": self.llama.cpu_percent() / self.cores,
                "llamaMb": memory_mb(self.llama),
                "backendMb": memory_mb(self.backend),
                "freeMb": psutil.virtual_memory().available / 2**20,
            })

    def __enter__(self):
        self.samples, self._running = [], True
        psutil.cpu_percent(); self.llama.cpu_percent()      # the first reading is always 0
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_):
        self._running = False
        self._thread.join()

    def summary(self) -> dict:
        def column(key): return [s[key] for s in self.samples] or [0]
        return {
            "systemCpuMeanPct": round(sum(column("systemCpu")) / len(column("systemCpu")), 1),
            "systemCpuPeakPct": round(max(column("systemCpu")), 1),
            "llamaCpuMeanPct": round(sum(column("llamaCpu")) / len(column("llamaCpu")), 1),
            "llamaMemoryPeakMb": round(max(column("llamaMb"))),
            "backendMemoryPeakMb": round(max(column("backendMb"))),
            "freeMemoryMinMb": round(min(column("freeMb"))),
        }


@contextmanager
def running_stack(slots: int = 8, threads: int = 6):
    """Start llama-server and the backend; stop both when the test is over."""
    log = open(ROOT / "docs" / "results" / "llama-server.log", "w")
    llama = subprocess.Popen(
        [str(ROOT / "tools/llama.cpp/llama-server.exe"),
         "-m", str(ROOT / "models/Qwen3-ASR-0.6B-Q8_0.gguf"),
         "--mmproj", str(ROOT / "models/mmproj-Qwen3-ASR-0.6B-Q8_0.gguf"),
         "-ngl", "0", "--no-mmproj-offload",        # CPU only
         "-t", str(threads), "-np", str(slots), "-c", "8192",
         "--host", "127.0.0.1", "--port", str(LLAMA_PORT)],
        stdout=log, stderr=subprocess.STDOUT)
    backend = None
    try:
        wait_until_ready(f"http://127.0.0.1:{LLAMA_PORT}/health")
        backend = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--port", str(BACKEND_PORT)],
            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={**__import__("os").environ,
                 "ASR_URL": f"http://127.0.0.1:{LLAMA_PORT}/v1/chat/completions"})
        wait_until_ready(f"http://127.0.0.1:{BACKEND_PORT}/")
        yield Monitor(psutil.Process(llama.pid), psutil.Process(backend.pid))
    finally:
        for process in (backend, llama):
            if process:
                process.terminate()
        log.close()
