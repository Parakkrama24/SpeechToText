# Real-Time Multilingual Speech-to-Text on CPU

A web app that plays a WAV file into **Qwen3-ASR** in 100 ms chunks, like one live call leg, and shows the transcript and latency while the audio is still streaming. English, Mandarin Chinese and Bahasa Indonesia. CPU only.

```
Browser (HTML/JS) --WebSocket--> FastAPI backend --HTTP--> llama-server (Qwen3-ASR-0.6B GGUF, CPU)
```
Architecture and scaling ideas: [docs/architecture.md](docs/architecture.md). Results and sizing: [docs/report.md](docs/report.md).

## Requirements
- Windows 10/11, x64. (The scripts use the Windows llama.cpp build. Other systems need a different build and the `llama-server` path in `scripts/stack.py` changed.)
- Python 3.11 or newer, `ffmpeg` on the PATH (only to prepare sample clips)
- About 1.5 GB of disk and 4 GB of free RAM

## Setup
Run these in PowerShell, in the project folder.

```powershell
# 1. Python packages
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt

# 2. llama.cpp CPU build (build b12857, the version used for the results)
mkdir tools\llama.cpp, models
curl.exe -L -o tools\llama.zip https://github.com/ggml-org/llama.cpp/releases/download/b12857/llama-b12857-bin-win-cpu-x64.zip
tar -xf tools\llama.zip -C tools\llama.cpp

# 3. Model files (about 1 GB). Run the same command again to resume an interrupted download.
$base = "https://huggingface.co/ggml-org/Qwen3-ASR-0.6B-GGUF/resolve/main"
curl.exe -L -C - -o models\Qwen3-ASR-0.6B-Q8_0.gguf       "$base/Qwen3-ASR-0.6B-Q8_0.gguf"
curl.exe -L -C - -o models\mmproj-Qwen3-ASR-0.6B-Q8_0.gguf "$base/mmproj-Qwen3-ASR-0.6B-Q8_0.gguf"

# 4. Sample clips: 8 per language from the FLEURS dataset, with reference text
python scripts\get_samples.py
```

## Run
Two terminals in the project folder.

**Terminal 1: the model server**
```powershell
.\tools\llama.cpp\llama-server.exe -m models\Qwen3-ASR-0.6B-Q8_0.gguf --mmproj models\mmproj-Qwen3-ASR-0.6B-Q8_0.gguf -ngl 0 --no-mmproj-offload -t 6 -c 4096 --host 127.0.0.1 --port 8080
```
`-ngl 0` and `--no-mmproj-offload` keep everything on the CPU. `-t 6` is the number of CPU threads (6 was as fast as any other setting on a 6-core machine).

**Terminal 2: the backend and web page**
```powershell
.\.venv\Scripts\python -m uvicorn backend.main:app --port 8000
```

Open <http://localhost:8000>, choose a WAV from `samples\`, and click **Start call**. Grey italic text is a partial result; black text is final.

**Input format:** 16 kHz, mono, 16-bit PCM WAV. Convert other files with
`ffmpeg -i input.mp3 -ar 16000 -ac 1 -c:a pcm_s16le output.wav`

## Measure
These scripts start their own model server (port 8081) and backend (port 8766), so they do not disturb the servers above. Close other heavy programs first and do not use the computer while they run.

```powershell
.\.venv\Scripts\python scripts\textmetrics.py   # self-check of the accuracy functions
.\.venv\Scripts\python scripts\benchmark.py     # accuracy, latency, CPU, memory (one call at a time, ~6 min)
.\.venv\Scripts\python scripts\load_test.py 1 2 3 4   # several calls at once (~8 min)
```
Results are written to `docs\results\`.

Settings can be changed through environment variables, for example `$env:PARTIAL_INTERVAL_SECONDS = "3"` before starting the backend.

## Project layout
| Path | Purpose |
|---|---|
| `backend/main.py` | WebSocket endpoint; one connection = one call leg |
| `backend/audio.py` | Format check, WAV conversion, loudness and pause detection |
| `backend/asr_client.py` | The only code that talks to the model server |
| `backend/config.py` | All tunable numbers |
| `frontend/` | Page, WAV parser and real-time chunk sender |
| `scripts/` | Sample download, benchmark, load test, accuracy functions |
| `docs/` | Plan, architecture, report, raw results |

## Errors the app handles
Not a WAV file or wrong format (shown in the page before connecting), wrong format announced to the backend, malformed messages, no audio, calls longer than 120 s, model server down or too slow (60 s timeout), and a client that disconnects mid-call (work is cancelled and memory freed).

## Samples and licence
Sample audio is from Google's [FLEURS](https://huggingface.co/datasets/google/fleurs) dataset; check its licence before redistributing. Qwen3-ASR is released under Apache 2.0.
