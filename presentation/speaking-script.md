# Speaking Script: Speech-to-Text, Live, on a CPU

**Target length:** about 9 to 10 minutes (about 1,000 spoken words, plus the live demo). **Slides:** `speech-to-text-presentation.html`. Press **F** for fullscreen, **→** for the next slide.

> **Important.** Tetherfi asked you to explain the work **in your own words**, and to **appear on camera**. Use this script as a base. Change any sentence that doesn't sound like you. Parts in **\[brackets\]** are for you to fill in. Say only things that are true for you. Read it aloud twice, then speak from the slide titles instead of reading.

---

## Before you press record (5-minute checklist)

- [ ] Close other programs. Check free memory (aim for 4 GB or more).

- [ ] Start the **model server** (terminal 1) and the **backend** (terminal 2). Commands are in `README.md`. Wait until the model server finishes loading (about 25 seconds).

- [ ] Open the app at `http://localhost:8000` in one browser tab and the slides in another.

- [ ] Test one sample so the model is "warm" (the first call is slower).

- [ ] Have these files ready: `samples\en_1.wav`, `samples\zh_2.wav`, `samples\id_2.wav`, and any non-WAV file (for example `README.md`).

- [ ] Camera on, your face visible, quiet room, sound check.

---

## Slide 1: Title (about 0:30)

Hello, my name is **\[your name\]**. **\[One or two sentences about you: your studies or background, and why this assignment interested you.\]**

This is my project for the Tetherfi technical assignment. I built a web app that turns speech into text, live, on a normal computer processor, without a GPU. It works in three languages: English, Mandarin Chinese, and Bahasa Indonesia.

## Slide 2: The challenge (about 0:35)

The task was to make an audio file behave like a live phone call.

First, send the audio in small pieces, at the speed of a real call. Second, recognise the speech with a model called Qwen3-ASR, using the CPU only. Third, show the text and the delay on a web page, while the audio is still playing.

**\[Optional, only if true: I had not worked with speech recognition before, so I learned it while building.\]**

## Slide 3: What I built (about 0:45)

My system has three parts.

On the left is the browser. It reads the audio file and sends small pieces of audio.

In the middle is the backend, written in Python with FastAPI. It receives the audio, finds the pauses, and cuts the audio into phrases.

On the right is the model. Qwen3-ASR runs inside llama.cpp, which is written in C++, and it runs only on the CPU.

The browser and the backend are separate. They talk only through a WebSocket. A WebSocket is a two-way connection, so the backend can push text to the page as soon as it has it.

## Slide 4: Chunks and phrases (about 0:50)

Each piece of audio is 100 milliseconds long. That is 3,200 bytes. So ten pieces go out every second, on a clock, like a real call.

I chose 100 milliseconds because very small pieces would mean many more messages for no benefit, and big pieces, like one second, would make pause detection slow.

On the right you can see the speech as bars. When the backend hears 0.7 seconds of quiet, it decides the phrase has ended and sends that phrase to the model. One more thing: recordings have very different volumes, so the "quiet" limit follows the volume of each call.

## Slide 5: Partial first, final later (about 0:45)

While a phrase is still being spoken, I show a **partial** result. It is a first guess, in grey. As more audio arrives, the guess improves. When the phrase ends, I get the **final** result, in black.

This is a real run on one test clip. You can see the grey text growing, and then the final sentence at the end.

This is not true streaming. The model reads a whole phrase each time, so I re-send the growing phrase. That choice will matter later.

## Slide 6: Technology choices (about 0:40)

I kept the tools simple. The frontend is plain HTML and JavaScript, so there is no build step and it is easy to explain. The backend is Python FastAPI, which has WebSocket and async support built in.

For the model, I used the smallest version, Qwen3-ASR 0.6B, in an 8-bit format. That file is about 805 megabytes, roughly half the size of the 16-bit one.

The assignment preferred a C++ runtime, so I used llama.cpp. It has a ready-made Windows version and official model files. I also found other C and C++ options, but I did not try them.

## Slide 7: Live demo (about 1:30, speak while you click)

Now the demo. **\[Switch to the browser tab with the app.\]**

1. **English.** *"I choose an English clip and press Start call."* Wait for grey text. *"The grey text appears while the audio is still playing. When the phrase ends, it turns black."* Point at the language and latency line.
2. **Chinese.** Choose `zh_2.wav`. *"Now Mandarin. The text appears the same way."*
3. **Indonesian.** Choose `id_2.wav`. *"And Bahasa Indonesia."*
4. **Error.** Choose a non-WAV file. *"If I choose a file that is not a WAV, I get a clear message, and nothing crashes."*

Say what you see in your own words. If something is slow, say so honestly: *"The first result takes a couple of seconds, because the model needs about a second of speech first."*

**\[Switch back to the slides.\]**

## Slide 8: Accuracy (about 0:40)

For accuracy, I used 8 clips in each language from a public test set called FLEURS, and compared my output with the correct text.

English had a word error rate of 7.7 percent. That means about 8 wrong words in every 100. Chinese had a character error rate of 3.0 percent. Indonesian had 5.6 percent.

This is a small sample, so treat these numbers as rough. The typical mistakes were names and foreign words, like the German word "Sie", which the model heard as "say".

## Slide 9: Speed and memory (about 0:45)

For speed, the model usually processed audio faster than real time. At the start it was about 0.2 times real time. Later the same test took about 0.35 to 0.4, so it got slower. I did not find the exact cause. My guess is heat or background programs, but I did not confirm that.

The model server used about 2 to 3 gigabytes of memory. My backend used only about 80 megabytes. Six threads was the best setting. Fewer threads were slower, and more did not help.

All of this was on my own laptop: an AMD Ryzen 5, six cores, 15 gigabytes of memory. It was not a clean server.

## Slide 10: Partial results were the hidden cost (about 1:00)

This is the most important finding. I tested several calls at the same time, and measured the **tail**: the seconds after the audio ends until the text is complete.

The red bars are my first design, with a partial result every second. With three calls at once, the tail reached 17 and a half seconds. With a partial every three seconds, black bars, it was about half. With no partials at all, grey bars, it was lower again.

The reason is that every partial sends the whole phrase again, so the model does much more work than the audio length. Also, the model's CPU use looked low, about 30 percent, yet the delay was high. So CPU alone did not show the problem. The delay did.

## Slide 11: Problems and fixes (about 0:50)

I found four problems.

First, recordings differ about a hundred times in loudness, so a fixed "quiet" limit failed. Now the limit follows the call's volume.

Second, a final result waited behind an old partial result. Now I cancel the partial when its phrase ends.

Third, very short audio made the model guess, sometimes in the wrong language. Now I wait for about one second of speech.

Fourth, one call kept the model busy. So partials now come every three seconds.

I want to be honest about one thing: the cancel fix helped one clip a lot, but my full test was too noisy to prove it helps overall.

## Slide 12: Sizing estimate (about 0:55)

The assignment asked how many servers 50 to 1,000 calls would need. This table is an **estimate**, not a measurement.

I measured about 2 calls on a 12-vCPU machine. I planned to use only 70 percent of that, so 1.4 calls per server. Then I divided. For example, 100 calls need about 72 servers.

This depends on one weak number: 2 calls. It came from a handful of tests, so the real value could be 1 or 3. I wrote that clearly in the report. If it is 1, everything doubles.

## Slide 13: Scaling (about 0:45)

If many calls arrive, I would change the design. A load balancer keeps each call on one backend. There would be many light backends. They would put work in a queue, where final results go before partial ones. Many model workers would take work from the queue, each on its own CPU cores.

The cheapest improvement is fewer partial results, which I measured. I would scale on delay, not on CPU percent, because CPU percent hid the problem. And I would refuse new calls when the delay gets too high, instead of making every call worse.

## Slide 14: Other models (about 0:40)

I researched three alternatives. I did not test them, so this comes from model pages.

SenseVoice-Small is claimed to be much faster, but I found only five languages and no Indonesian. Whisper, with whisper.cpp, supports many languages and has small sizes, but I have not tested its accuracy on my languages. A streaming model like Zipformer would remove the repeated work, but I found only Chinese and English.

If I had more time, I would test Whisper on the same 24 clips first.

## Slide 15: Limits and next steps (about 0:35)

The limits: my tests are small, with 24 clips and 2 to 8 calls. The laptop was shared, and its speed changed between runs. The pause detection only uses loudness. And the first partial can be wrong.

Next, I would try Whisper and a streaming model, run the load test on a quiet machine, try several small model servers, and use a trained speech detector.

## Slide 16: What I learned (about 0:35)

I learned three things. First, a good model is not enough. The design around it matters. Second, CPU percent can hide a bottleneck, and delay shows it. Third, small honest numbers are better than big guesses.

Thank you for watching. **\[Optional closing line in your own words.\]**

---

## Likely questions (practise your answers)

1. **Why two tasks per call in the backend?** So audio keeps arriving while the model is busy.
2. **Why a WebSocket and not normal HTTP requests?** It is two-way and keeps one open connection per call.
3. **What is real-time factor?** Processing time divided by audio length. 0.3 means 10 seconds of audio takes 3 seconds.
4. **Why were partials expensive?** Each partial re-processes the whole phrase so far.
5. **What would you change first for many calls?** Fewer partials, then a queue with priority for final results.
6. **What does 7.7% word error rate mean?** About 8 wrong words per 100 in the correct text.