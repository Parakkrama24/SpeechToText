# Report: Real-Time Multilingual Speech-to-Text on CPU

**Labels:** **[M]** = measured on my laptop. **[E]** = estimate or reasoning. **[R]** = from web research, not tested by me.

## 1. What I built
A web app that plays a 16 kHz mono 16-bit WAV into Qwen3-ASR in 100 ms chunks at real-time speed, like one call leg. Text comes back while the audio is playing: grey partial results, then black final results per phrase. The page shows language, first-text latency, final latency and model time. Details of the design are in `architecture.md`.

| Part | Choice | Why |
|---|---|---|
| Frontend | Plain HTML and JavaScript | No build step; easy to explain and run |
| Backend | Python FastAPI, WebSocket | Built-in async and WebSocket support; two-way streaming |
| Model | Qwen3-ASR-0.6B, Q8_0 GGUF | Required model family; smallest size; Q8 about halves the file (805 MB vs 1,509 MB) |
| Runtime | llama.cpp b12857 CPU build (C++) | The preferred C++ option, with official GGUF files and a ready-made Windows binary |
| Frontend and backend | Separate; WebSocket is the interface | Required by the assignment |

**Chunk size: 100 ms (1,600 samples, 3,200 bytes).** A 20 ms chunk would mean five times more messages for no benefit, since the model works on whole phrases. A 1 s chunk would delay pause detection by up to a second. 100 ms keeps pause detection fine-grained and the message rate low (10 per second per call).

## 2. Hardware and software tested
| Item | Value |
|---|---|
| CPU | AMD Ryzen 5 5600H, 6 cores / 12 threads (laptop) |
| RAM | 15.4 GB |
| OS | Windows 11 (build 26200), plugged in, High performance power plan |
| Runtime | llama.cpp b12857, CPU build; `-ngl 0 --no-mmproj-offload` (no GPU) |
| Model | Qwen3-ASR-0.6B Q8_0 + audio encoder (mmproj) Q8_0 |
| Settings | 6 threads, 8 slots, context 8192 for the benchmarks |

The laptop was also running a browser, an editor and background Windows services, and my test callers ran on the same machine. Free memory fell as low as 0.7 to 1.9 GB during tests. **Treat all numbers as "a busy shared laptop", not a clean server.**

## 3. Approach and what I found
**Streaming method.** The model server takes a complete WAV per request and has no incremental mode in my setup. So I used *pseudo-streaming*: cut the call into phrases with a loudness-based pause detector (0.7 s of quiet, or 12 s maximum), and re-process the growing phrase to give partial results. This works but has a cost, explained in section 7.

**Pause detector.** The sample clips differ in loudness by about 100 times **[M]** (peak level 67 to 5,813), so a fixed loudness limit fails. The limit follows the loudest sound heard so far in the call.

**Problems found and fixed**
- Very short audio makes the model guess, sometimes in the wrong language (a Thai and a Cyrillic first guess appeared). The first partial now waits for about 1 s of speech. Some wrong first guesses remain.
- A final result waited behind an out-of-date partial, adding up to several seconds. A partial is now cancelled when its phrase ends. In one clip this cut the tail from 10.5 s to 1.4 s, but the full 24-clip benchmark did not show a clear gain because the laptop was slower during that second run. **I cannot prove the fix helped overall.**
- Reading memory of the backend measured only a launcher process (4 MB). Fixed; the backend uses about 70 to 90 MB **[M]**.

## 4. Accuracy **[M]**
24 clips from the FLEURS test set (8 per language), one call at a time, partials every 1 s. Text normalised before scoring (punctuation, case, Chinese numerals to digits).

| Language | Metric | Error rate | Reference words / characters |
|---|---|---|---|
| English | Word error rate | **7.7%** | 156 |
| Chinese | Character error rate | **3.0%** | 301 |
| Indonesian | Word error rate | **5.6%** | 125 |

Observations: the language label was correct in the 9 clips I checked early on (the benchmark did not record it for all 24). Typical errors are proper nouns and foreign words ("Sie" heard as "say" or "sif"), and the model sometimes appends invented words at the end of a long Chinese phrase (clip `zh_4`: 7 errors in 83 characters). Eight clips per language is a small sample, so the percentages are rough. Accuracy did not change between my two benchmark runs.

## 5. Latency **[M]**
"First text" = from the first detected speech to the first text on screen. "Tail" = from the end of the audio until the transcript is complete. Medians over 8 clips per language, one call at a time, partials every 1 s:

| Run | | English | Chinese | Indonesian |
|---|---|---|---|---|
| Before cancelling stale partials | First text | 2.4 s | 2.5 s | 2.2 s |
| | Tail | 3.9 s | 1.6 s | 4.6 s |
| After (a slower period for the laptop) | First text | 2.6 s | 3.4 s | 2.8 s |
| | Tail | 4.4 s | 3.7 s | 4.9 s |

Tails ranged from 0.4 s to 10.5 s. Only 5 to 10 of 24 clips finished within 3 s. **My original 3 s target was not met with 1 s partials.** With partials every 3 s, one call had a tail of 0.1 s (median) and 2.6 s (95th percentile) **[M]**; see section 7.

**Model speed alone.** In the first test (laptop cool, nothing else running) the model processed audio at 0.20 to 0.25 times real time (2.8 s for 11.5 s of audio). An hour later the same clip needed 0.35 to 0.39 **[M]**. I did not find the cause: power settings were fine, and the clock showed full speed, but I could not read the actual boost or temperature. Heat or background load is my guess **[E]**.

**Threads.** 6, 8 and 12 threads gave the same speed (0.36 to 0.38 of real time); 3 and 4 threads were slower (0.44 to 0.49) **[M]**. So the speed is not limited by thread count above 6.

## 6. CPU and memory **[M]**
| Measure | Result |
|---|---|
| Model server memory | About 2.0 to 2.3 GB under load; peak 3.0 GB during the 24-clip run (larger settings, longer run) |
| Backend memory | 70 to 90 MB |
| Whole machine CPU, one call, partials every 1 s | 74% average, 100% peak |
| Whole machine CPU, one call, partials every 3 s | 37% average |
| Whole machine CPU, one call, no partials | 23% average |

The model server's own CPU reading (8 to 34% of the machine) did not add up to the whole-machine figure, and I did not fully explain the gap. Other programs and my test callers account for part of it. The whole-machine figure is the more trustworthy one.

## 7. Concurrency test **[M]**
Callers start 0.3 s apart and each plays two clips in a row (mixed languages). So each level has only 2 to 8 calls, and p95 is based on very few points. Tail = time from end of audio until the transcript is complete. No call failed.

| Calls at once | Tail p50 / p95, partials every 1 s | every 3 s | no partials | CPU (whole machine), 1 s / 3 s / none |
|---|---|---|---|---|
| 1 | 1.7 / 4.8 s | 0.1 / 2.6 s | 0.4 / 2.4 s | 74 / 37 / 23% |
| 2 | 7.4 / 10.2 s | 5.3 / 5.3 s | 1.8 / 3.3 s | 84 / 64 / 30% |
| 3 | 6.4 / 17.5 s | 5.0 / 9.6 s | 0.8 / 6.6 s | 88 / 73 / 33% |
| 4 | not run (stopped) | 8.8 / 10.8 s | 3.8 / 7.0 s | n/a / 68 / 47% |

**Key finding: the partial results are the main cost.** Every partial re-processes the whole phrase so far, so a single call asks the model to work far more than the audio length. With 1 s partials one call kept the model busy, and a second call made everything slow. Cutting partials to every 3 s roughly halved the tail, and removing them cut it further. This is a design trade-off: fewer partials means text appears later (first text rose from about 1.9 s to 3.7 s with 3 s partials, and to 8 s or more with no partials, because the first text then waits for the end of the phrase).

**Capacity of this laptop, using the limit "p95 tail of 5 s or less":** about **1 call** as first built, **1 to 2 calls** with 3 s partials (2 calls gave 5.3 s, just over), and **2 calls** with no partials. I changed the default partial interval to 3 s because of this.

## 8. Sizing estimate **[E]**
Based on the measurement above: with 3 s partials, one 12-vCPU server (this laptop's size) handles about **2 calls** at the limit. To leave headroom I plan servers to run at 70% of that: 1.4 calls per server. Assuming servers scale independently (calls stick to one server; there is no shared state):

| Call legs | Estimated vCPU | Estimated RAM | Estimated servers (12 vCPU, 8 GB) | Reason |
|---|---|---|---|---|
| 50 | 432 | 288 GB | 36 | 50 ÷ 1.4, rounded up |
| 100 | 864 | 576 GB | 72 | same rule |
| 200 | 1,716 | 1,144 GB | 143 | same rule |
| 500 | 4,296 | 2,864 GB | 358 | same rule |
| 1,000 | 8,580 | 5,720 GB | 715 | same rule |

**Assumptions**
- Capacity 2 calls per 12 vCPU comes from a handful of calls and one machine, so it could easily be 1 or 3. If the true capacity is 1 call, double all numbers; with no partials (about 2 to 3 calls) the numbers drop by 20 to 30%.
- 8 GB per server: the model server used 2.0 to 3.0 GB plus the backend and operating system. A server could run with less, but my laptop dipped under 1 GB free at 15 GB, so I kept spare room.
- A cloud vCPU is usually one hyperthread, so 12 vCPU is about the same as this laptop. A server CPU may be faster, or may be slower per thread. I did not test that.
- This is far more than a real design would need. Section 9 lists the biggest savings: removing the repeated work is likely to matter more than adding servers.

## 9. Scaling design
See `architecture.md`. In short: stateless backends behind a load balancer; a shared queue that serves finals before partials; many model workers pinned to their own cores; scaling on queue length and latency instead of CPU; and limiting new calls when latency is too high. Fewer partials is the cheapest improvement, shown by my own measurement.

## 10. C++ runtime findings
- llama.cpp (C++) runs Qwen3-ASR-0.6B from official GGUF files on CPU, with a prebuilt Windows binary. This is what I used, and it worked for all three languages.
- I found other C or C++ options but did not try them **[R]**: a pure C implementation (antirez/qwen-asr), a ggml implementation (predict-woo/qwen3-asr.cpp) and CrispASR. One model card warns that outputs differ between implementations, so results should be compared before choosing.
- With llama.cpp every request starts from scratch, which is why partials are expensive. The model's own materials describe a streaming mode **[R]**, but I did not find a way to use it through this runtime.

## 11. Alternatives researched **[R]** (not tested by me)
| Option | What I found | Compared with Qwen3-ASR |
|---|---|---|
| SenseVoice-Small (FunASR) | Non-autoregressive. The authors claim 70 ms for 10 s of audio. A third party reports about 20 times real time on CPU. The model cards list five languages (Chinese, English, Cantonese, Japanese, Korean) and I found no Indonesian | Likely much lighter and faster, and good for Chinese and English. **Does not meet the Indonesian requirement** as far as I could find |
| Whisper via whisper.cpp or faster-whisper | Multilingual models in several sizes, with CPU runtimes and int8 quantisation. Base is 142 MiB and small 466 MiB on disk. I found no measured CPU speed for Indonesian | Likely a smaller, easier-to-run option. Accuracy on these three languages untested. It also processes whole windows, so the same re-processing cost applies |
| sherpa-onnx streaming Zipformer | A true streaming model: it keeps its state and does not re-process earlier audio. Small Chinese-English models exist. I found no Indonesian streaming model | Would remove the main cost I found. Needs separate models per language, and Indonesian is unsolved |

**What I would test next**
1. Whisper base and small (multilingual) on the same 24 clips: error rate, speed and memory.
2. A streaming Zipformer for Chinese and English, to measure how much CPU true streaming saves.
3. The same load test on a quiet machine, with the test callers on another computer.
4. Several small model servers instead of one, each pinned to its own cores.
5. A trained speech detector instead of loudness.

## 12. Limitations
- Small samples: 24 clips, 2 to 8 calls per load level, mostly single runs. Differences of a second or two between runs are within the noise I saw.
- The laptop was shared and its speed changed between runs; the test callers used the same CPU.
- The pause detector uses loudness only, so noise can look like speech and quiet speech can be missed.
- A phrase cut at 12 s can split a word, and a long phrase takes several seconds to finalise.
- The first partial is sometimes wrong, even in the wrong language.
- I did not test the page in browsers other than one, microphone input, files longer than 2 minutes, or noisy or telephone-quality audio.
- The accuracy benchmark ran with 1 s partials. I did not repeat it with the new 3 s default; the final text should not depend on partials, but I did not confirm that.

## 13. Conclusions
1. Qwen3-ASR-0.6B on CPU through llama.cpp gives good accuracy in all three languages (3 to 8% error) and fits in about 2 to 3 GB.
2. Running it in a call-like way on a CPU is hard: this laptop handles only about 1 to 2 live calls at a time with acceptable latency.
3. The biggest cost is my own design: repeating work for partial results. Reducing partials doubled the usable load in my test. A model that truly streams would likely help more.
4. CPU percentage was a misleading signal; latency exposed the problem first.
5. My numbers are small and noisy. They are good enough to reason about the shape of the problem, not to buy servers.
