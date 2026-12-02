# Project Plan: Real-Time Multilingual Speech-to-Text on CPU

**Deadline:** 2 days (planned from 30 November 2026) · **Effort budget:** about 10 focused hours · **Status date:** 30 November 2026

## 1. Objective
Build a web app that streams a WAV file to Qwen3-ASR in small chunks, like one live call leg, shows the transcript and latency while audio is still playing, runs on CPU only, and is measured honestly.

**Success means:**
1. English, Mandarin and Bahasa Indonesia work end to end.
2. Text appears before the audio finishes.
3. Latency, CPU, memory, accuracy and concurrency are measured.
4. I can explain every file and decision myself.

## 2. Scope
| In scope | Out of scope |
|---|---|
| WAV file streamed as a simulated call | Microphone or telephony integration |
| 16 kHz, mono, 16-bit PCM input | Other audio formats and resampling |
| One machine, several concurrent streams | Actually running 50 to 1,000 calls |
| Simple UI | Login, database, production deployment |
| Alternative models compared by research | Building a second model pipeline |

## 3. Test environment
| Item | Value |
|---|---|
| CPU | AMD Ryzen 5 5600H, 6 cores / 12 threads |
| RAM | 15.4 GB (about 1 GB was free when first checked) |
| Disk free | About 8 GB |
| OS | Windows 11 |
| Tools | Python 3.14, Node 24, ffmpeg. No C++ compiler |

## 4. Architecture
```mermaid
flowchart LR
    UI["Web UI<br/>HTML + JavaScript"] -- "WebSocket: 100 ms PCM chunks" --> API["Backend<br/>Python FastAPI"]
    API -- "HTTP: one phrase as WAV" --> ASR["llama-server<br/>Qwen3-ASR 0.6B, CPU"]
    ASR -- "text" --> API
    API -- "partial / final text + latency" --> UI
```

### Technology choices
| Part | Choice | Reason | Main drawback |
|---|---|---|---|
| Model | Qwen3-ASR 0.6B | Required family; smallest version | Probably less accurate than 1.7B |
| Quantisation | Q8_0 | About half the size of 16-bit files | Accuracy effect not yet measured |
| Runtime | llama.cpp (C++), CPU build | Preferred C++ option; no compiler needed | Behaviour may differ from the official implementation |
| Backend | FastAPI | Built-in WebSocket and async support | Python adds some overhead |
| Streaming | WebSocket | Two-way, carries binary audio | Needs disconnect handling |
| Frontend | Plain HTML and JavaScript | No build step, easy to explain | Basic appearance |

**Fallback:** if llama.cpp fails the feasibility test, use the official Python/Transformers package and document why.

## 5. Design
### Audio chunks
100 ms = 1,600 samples = 3,200 bytes. This is a starting choice: small enough to feel live, without too many messages. Chunks are sent at real-time speed.

### Streaming method
The plan is *pseudo-streaming*:
- Buffer incoming chunks into the current phrase.
- About every 1 s, transcribe the phrase so far and send a **partial** result.
- After about 500 ms of silence, or 12 s of speech, send a **final** result and start a new phrase.
- Only one model request per call at a time. Skip a partial if busy; never skip a final.

### Messages
| Direction | Message | Content |
|---|---|---|
| UI → backend | `start` | Sample rate, channels, bits |
| UI → backend | binary | PCM chunk |
| UI → backend | `stop` | End of audio |
| Backend → UI | `ready` | Session accepted |
| Backend → UI | `partial`, `final` | Text and latency |
| Backend → UI | `done` | Call summary |
| Backend → UI | `error` | Code and readable message |

### Error cases
| Case | Expected behaviour |
|---|---|
| Not a WAV file, or wrong format | Rejected with a clear message |
| Model server down or too slow | Error shown; backend keeps running |
| Connection lost mid-call | Pending work cancelled, buffer freed |

### Code layout
```
backend/   main.py, audio.py, asr_client.py, config.py
frontend/  index.html, app.js, style.css
scripts/   get_samples.py, benchmark.py, load_test.py
docs/      PROJECT_PLAN.md, NOTES.md, report.md, architecture.md
samples/   WAV clips and references.json
README.md, requirements.txt
```

## 6. Work plan
Each phase ends with a check and a learning review. The next phase starts only after both.

| # | Phase | Time | Output | Done when |
|---|---|---|---|---|
| 1 | Feasibility test | 1.5 h | Model running; first measurements | All 3 languages readable, RTF below about 0.5 |
| 2 | Basic pipeline | 2 h | UI → backend → model → UI | A file streams and its transcript appears |
| 3 | Live behaviour | 2 h | Partials, finals, latency, errors | Text appears during audio; 3 error cases pass |
| 4 | Benchmarks and load test | 1.5 h | Scripts and result files | All measurements in section 7 recorded |
| 5 | Report and documents | 1.5 h | Report, README, diagrams, sizing | README works from a fresh start |
| 6 | Video | 1.5 h | Recorded presentation and demo | All topics in section 10 covered |

**Day 1:** phases 1 to 3 (5.5 h). **Day 2:** phases 4 to 6 (4.5 h). There is no spare time in the budget, so section 9 lists what to cut.

## 7. Measurement plan
| Measure | Definition | Method |
|---|---|---|
| First-text latency | Speech start to first text on screen | Timestamps |
| Final latency | End of speech to final text, including the silence wait | Timestamps |
| RTF | Processing time ÷ audio length | Benchmark script |
| CPU | Average and peak during streams | `psutil` |
| Memory | Resident memory of model server and backend | `psutil` |
| Accuracy | Word error rate (en, id), character error rate (zh) | Compare with references, after normalising case, punctuation and number format |
| Concurrency | 1, 2, 3, 4, 6, 8 streams | Load script |

**Capacity limit (our own definition):** the highest stream count where 95% of final results arrive within 3 s and average CPU stays under about 80%.

**Sizing:** servers = ceil(call legs ÷ (measured streams per server × 0.7)), filled in for 50, 100, 200, 500 and 1,000. The 0.7 leaves headroom. These rows will be labelled **estimates**.

**Test conditions to record:** free memory before each run, power mode, runtime version, thread settings, and whether the load generator ran on the same machine.

## 8. Risks
| Risk | Effect | Response |
|---|---|---|
| Low free memory (already stopped one download) | Failed runs, distorted results | Close heavy apps; aim for 4 GB free |
| Slow or unreliable network | Delays | Resumable downloads and retries |
| Runtime gives poor results for a language | Requirement missed | Test in phase 1; use fallback |
| Model too slow on this CPU | Partials lag behind | Re-transcribe less often; tune threads |
| Simple pause detection fails on noise | Poor phrase breaks | Make thresholds adjustable; list as limitation |
| Time overrun | Incomplete submission | Follow section 9 |

## 9. If time runs short
Cut in this order: UI styling, extra benchmark clips, higher load levels.
Never cut: three-language demo, error handling, measured results, report, video.

## 10. Deliverables checklist
- [ ] Source code: UI, backend, ASR integration, test and load scripts
- [ ] README with install and run steps
- [ ] Demo in English, Mandarin and Indonesian
- [ ] Report: hardware, approach, latency, CPU and memory, accuracy, concurrency, sizing, limitations, conclusions
- [ ] Explanation of technology choices and chunk size
- [ ] C++ runtime findings
- [ ] Architecture diagram, plus a scaling design
- [ ] Alternative model or runtime comparison: CPU, memory, real-time ease, languages, next tests
- [ ] Video where I appear and speak: introduction, approach, frontend, backend, streaming, model, architecture, decisions, challenges, results, lessons, next steps, working demo

## 11. How I will learn the code
1. Walk through each new file block by block.
2. Explain the data flow back in my own words.
3. Change one setting and observe the effect.
4. Write key points in `docs/NOTES.md`.

## 12. Current status
| Item | Status |
|---|---|
| Sample clips (3 per language) and references | Done |
| `scripts/get_samples.py`, `.gitignore` | Done |
| llama.cpp (build 12857) and Q8_0 model download | Done (1 December), model checksums verified |
| Feasibility test (phase 1) | **Passed**: see below and `docs/results/feasibility.json` |
| Basic pipeline (phase 2) with the real model | Done, browser test passed with `en_1.wav` |
| Live partials, pause detection, latency (phase 3) | Built and tested by script; browser check pending |
| Benchmarks and load test (phase 4) | Done: `docs/results/` |
| Report, README, architecture (phase 5) | Drafted: `docs/report.md`, `README.md`, `docs/architecture.md`; README not yet tested from scratch |
| Video (phase 6) | Not started |

### Phase 3 observations (for the report)
- The pause threshold adapts to call volume, because sample loudness differs by about 100 times.
- Pause is set to 0.7 s (the plan said about 0.5 s). Chinese clips split into two phrases.
- The first partial is sometimes wrong, even in the wrong language, probably from faint noise plus very short speech.
- Final latency in one real-time run of 9 clips: 1.4 to 4.1 s, with one outlier of 14.2 s. Three repeats of that clip gave 2.7 to 4.6 s.
- Free RAM was only 0.3 GB after the repeats; memory pressure is a possible cause of the outlier, not confirmed.
- This is above the proposed 3 s limit for some clips even with one stream.
- Next to test: a Silero-style speech detector, a longer partial interval, and cancelling a partial when a phrase ends.

### Feasibility results (measured, 9 clips, one at a time)
- CPU only, 6 threads, `-ngl 0 --no-mmproj-offload`, context 4096.
- Clips of 7.7 to 13.9 s took 1.8 to 2.9 s each: RTF 0.20 to 0.25.
- Model server memory after the run: working set about 1.2 GB, peak about 1.7 GB.
- Server ready about 23 s after starting.
- Language detected correctly for all 9 clips.
- Transcripts are readable, with some word errors (for example "Sie" heard as "say" or "sif"). WER and CER not yet calculated.
- Chinese numbers come out as Chinese characters while references use digits, so scoring must normalise them.
