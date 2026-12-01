"use strict";

const CHUNK_MS = 100;

const $ = (id) => document.getElementById(id);

function setStatus(text, isError = false) {
  $("status").textContent = text;
  $("status").className = isError ? "error" : "";
}

// A WAV file is "RIFF", a size, "WAVE", then blocks. Each block has a 4-letter
// name and a 4-byte size. "fmt " describes the audio and "data" holds the PCM.
function parseWav(buffer) {
  const view = new DataView(buffer);
  const name = (at) => String.fromCharCode(...new Uint8Array(buffer, at, 4));
  if (buffer.byteLength < 12 || name(0) !== "RIFF" || name(8) !== "WAVE") {
    throw new Error("This is not a WAV file.");
  }
  let format = null;
  let at = 12;
  while (at + 8 <= buffer.byteLength) {
    const size = view.getUint32(at + 4, true); // true = little-endian
    const body = at + 8;
    if (name(at) === "fmt " && size >= 16 && body + 16 <= buffer.byteLength) {
      format = {
        encoding: view.getUint16(body, true), // 1 = linear PCM
        channels: view.getUint16(body + 2, true),
        sampleRate: view.getUint32(body + 4, true),
        bitsPerSample: view.getUint16(body + 14, true),
      };
    } else if (name(at) === "data") {
      if (!format) throw new Error("WAV file has no format block.");
      if (format.encoding !== 1) throw new Error("WAV file is not linear PCM.");
      const length = Math.min(size, buffer.byteLength - body);
      return { ...format, pcm: buffer.slice(body, body + length) };
    }
    at = body + size + (size % 2); // blocks start on even positions
  }
  throw new Error("WAV file has no audio data.");
}

// Send chunks at the speed of a real call. We ask "how many chunks are due by
// now?", so a late timer catches up instead of slowing the call down.
function streamChunks(socket, wav) {
  const chunkBytes = (wav.sampleRate * wav.channels * (wav.bitsPerSample / 8) * CHUNK_MS) / 1000;
  const startedAt = performance.now();
  let sent = 0;
  const timer = setInterval(() => {
    if (socket.readyState !== WebSocket.OPEN) {
      clearInterval(timer);
      return;
    }
    // A chunk is due once its audio would have been spoken.
    const due = Math.floor((performance.now() - startedAt) / CHUNK_MS);
    while (sent < due && sent * chunkBytes < wav.pcm.byteLength) {
      socket.send(wav.pcm.slice(sent * chunkBytes, (sent + 1) * chunkBytes));
      sent += 1;
    }
    const seconds = Math.min(sent * CHUNK_MS, (wav.pcm.byteLength / chunkBytes) * CHUNK_MS) / 1000;
    setStatus(`Streaming… ${seconds.toFixed(1)} s sent`);
    if (sent * chunkBytes >= wav.pcm.byteLength) {
      clearInterval(timer);
      socket.send(JSON.stringify({ type: "stop" }));
      setStatus("Waiting for the final transcript…");
    }
  }, CHUNK_MS / 2);
}

// One paragraph per phrase. A partial result is later replaced by the final one.
function showPhrase(message) {
  let line = $(`phrase-${message.phrase}`);
  if (!line) {
    line = document.createElement("p");
    line.id = `phrase-${message.phrase}`;
    $("transcript").append(line);
  }
  line.className = message.type; // "partial" or "final"
  line.textContent = message.text; // textContent never runs text as HTML
}

function showLatency(message) {
  const parts = [`Language: ${message.language}`];
  if (message.firstTextMs !== null) parts.push(`First text: ${message.firstTextMs} ms`);
  if (message.type === "final") parts.push(`Final latency: ${message.latencyMs} ms`);
  parts.push(`Model time: ${message.processingMs} ms`);
  $("latency").textContent = parts.join(" · ");
}

function startCall(wav) {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/ws`);
  let finished = false; // true once we got "done" or "error"

  socket.onopen = () => {
    const { sampleRate, channels, bitsPerSample } = wav;
    socket.send(JSON.stringify({ type: "start", sampleRate, channels, bitsPerSample }));
  };

  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.type === "ready") {
      streamChunks(socket, wav);
    } else if (message.type === "partial" || message.type === "final") {
      showPhrase(message);
      showLatency(message);
    } else if (message.type === "done") {
      finished = true;
      setStatus($("transcript").childElementCount ? "Done" : "Done: no speech detected.");
    } else if (message.type === "error") {
      finished = true;
      setStatus(`Error: ${message.message}`, true);
    }
  };

  socket.onclose = () => {
    if (!finished) setStatus("Error: connection to the server was lost.", true);
    $("start").disabled = false;
  };
}

$("start").onclick = async () => {
  const file = $("file").files[0];
  if (!file) return setStatus("Choose a WAV file first.", true);
  $("start").disabled = true;
  $("transcript").textContent = "";
  $("latency").textContent = "";
  try {
    const wav = parseWav(await file.arrayBuffer());
    setStatus("Connecting…");
    startCall(wav);
  } catch (error) {
    setStatus(`Error: ${error.message}`, true);
    $("start").disabled = false;
  }
};
