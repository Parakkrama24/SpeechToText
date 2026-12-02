# Architecture

## Current solution (one machine)
```mermaid
flowchart LR
    subgraph Browser
      UI["Web UI<br/>choose WAV, parse header,<br/>send 100 ms chunks in real time"]
    end
    subgraph Backend["FastAPI backend (one process)"]
      WS["/ws endpoint<br/>one connection = one call leg"]
      REC["receive_audio task<br/>pause detection -> phrases"]
      DEC["decode_audio task<br/>one model request at a time"]
      WS --> REC --> DEC
    end
    subgraph Model["llama-server (separate process)"]
      ASR["Qwen3-ASR 0.6B Q8_0<br/>CPU only"]
    end
    UI -- "WebSocket: start, PCM chunks, stop" --> WS
    DEC -- "HTTP: phrase as WAV (base64)" --> ASR
    ASR -- "language + text" --> DEC
    DEC -- "partial / final text + latency" --> UI
```

### One call, step by step
1. The browser reads the WAV header and checks the format.
2. It opens a WebSocket and sends `start`. The backend checks the format and answers `ready`.
3. The browser sends 3,200-byte chunks (100 ms of audio), paced by the clock.
4. For each chunk the backend measures loudness. A pause of 0.7 s (or 12 s of speech) ends a phrase.
5. While a phrase is open, a partial result is requested about every second. When it ends, a final result is requested.
6. Text goes back over the same WebSocket with latency figures. The page replaces a grey partial with black final text.

### Why these pieces
| Decision | Reason |
|---|---|
| Model server in its own process | The model is heavy and slow; keeping it separate lets the backend stay responsive and lets the model server be restarted or scaled on its own |
| WebSocket | Two-way and carries binary audio; the server can push text without being asked |
| Two tasks per call | Audio keeps arriving while the model is busy |
| Final results never skipped, partials may be | A partial is only a preview; a final is the answer |
| A partial is cancelled when its phrase ends | A final must not wait behind an out-of-date partial |

## Scaling to many calls
```mermaid
flowchart TB
    Clients["Many callers"] --> LB["Load balancer<br/>WebSocket aware, sticky per call"]
    LB --> B1["Backend 1"] & B2["Backend 2"] & B3["Backend N"]
    B1 & B2 & B3 --> Q["Job queue<br/>finals have priority over partials"]
    Q --> W1["ASR worker 1<br/>1 model, pinned CPU cores"] & W2["ASR worker 2"] & W3["ASR worker M"]
    W1 & W2 & W3 -. "queue depth, latency" .-> Auto["Autoscaler + monitoring"]
```

What I would change, in order of expected benefit:

1. **Spend model time on finals first.** In my load test the model, not the network, was the bottleneck. A shared queue with priorities gives finals precedence and drops stale partials.
2. **Fewer or smarter partials.** Each partial re-processes the whole phrase, so partial cost grows with phrase length. Use longer intervals, or none, for calls under load; the load-test results in the report show how much this matters.
3. **Stateless backends behind a load balancer.** A call lives on one backend for its whole length (sticky connection). Backends are cheap, so add more as needed.
4. **Many model workers, each pinned to its own cores.** Measured thread count made no difference between 6 and 12, so several small workers are likely better than one big one. Not yet tested.
5. **Scale on queue depth and latency, not CPU.** CPU use stayed misleadingly low while latency grew.
6. **Admission control.** Refuse or queue new calls when latency passes a limit, instead of making every call worse.
7. **Better speech detection** (a trained detector instead of loudness) so silence is never sent to the model.
8. **Try other models** for a cheaper first stage: see the alternatives in the report.
