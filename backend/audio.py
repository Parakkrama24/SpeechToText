"""Audio format checks, conversion and splitting a call into phrases."""
import io
import math
import wave
from array import array
from dataclasses import dataclass, field

from . import config


def check_format(start: dict) -> str | None:
    """Return a readable problem with the announced format, or None if it is fine."""
    expected = {
        "sampleRate": config.SAMPLE_RATE,
        "channels": config.CHANNELS,
        "bitsPerSample": config.BITS_PER_SAMPLE,
    }
    for key, value in expected.items():
        if start.get(key) != value:
            return f"{key} must be {value}, got {start.get(key)}"
    return None


def pcm_to_wav(pcm: bytes) -> bytes:
    """Put a WAV header in front of raw PCM, because the model expects a WAV."""
    buffer = io.BytesIO()                      # a file that lives in memory
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(config.CHANNELS)
        wav.setsampwidth(config.BITS_PER_SAMPLE // 8)
        wav.setframerate(config.SAMPLE_RATE)
        wav.writeframes(pcm)
    return buffer.getvalue()


def rms(chunk: bytes) -> float:
    """Loudness: square every sample, take the mean, then the square root."""
    samples = array("h", chunk)                # "h" = signed 16-bit integers
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


@dataclass
class Phrase:
    """The audio between two pauses."""
    number: int
    pcm: bytearray = field(default_factory=bytearray)
    speech_chunks: int = 0
    silent_bytes: int = 0       # quiet audio since the last speech
    partial_bytes: int = 0      # audio length at the last partial result
    last_speech_at: float = 0   # when the latest speech chunk arrived

    @property
    def has_speech(self) -> bool:
        return self.speech_chunks >= config.MIN_SPEECH_CHUNKS


class Segmenter:
    """Cuts one call's audio stream into phrases. Each call has its own."""

    def __init__(self):
        self.peak = 0.0
        self.current = Phrase(number=1)

    def add(self, chunk: bytes, now: float) -> Phrase | None:
        """Add a chunk. Return the phrase if this chunk completed it."""
        phrase = self.current
        phrase.pcm.extend(chunk)

        loudness = rms(chunk)
        self.peak = max(self.peak, loudness)
        threshold = max(config.MIN_SPEECH_RMS, self.peak * config.SPEECH_PEAK_RATIO)
        if loudness > threshold:
            phrase.speech_chunks += 1
            phrase.silent_bytes = 0
            phrase.last_speech_at = now
        else:
            phrase.silent_bytes += len(chunk)

        paused = phrase.silent_bytes >= config.END_SILENCE_SECONDS * config.BYTES_PER_SECOND
        too_long = len(phrase.pcm) >= config.MAX_PHRASE_SECONDS * config.BYTES_PER_SECOND
        if (phrase.has_speech and paused) or too_long:
            return self.close()
        return None

    def close(self) -> Phrase | None:
        """End the current phrase. Return it only if it contains speech."""
        phrase = self.current
        if not phrase.has_speech:
            self.current = Phrase(number=phrase.number)   # drop pure silence
            return None
        self.current = Phrase(number=phrase.number + 1)
        return phrase

    def partial_due(self) -> bool:
        phrase = self.current
        new_bytes = len(phrase.pcm) - phrase.partial_bytes
        return (
            phrase.speech_chunks >= config.MIN_PARTIAL_SPEECH_CHUNKS
            and phrase.silent_bytes < config.PARTIAL_MAX_SILENCE_SECONDS * config.BYTES_PER_SECOND
            and new_bytes >= config.PARTIAL_INTERVAL_SECONDS * config.BYTES_PER_SECOND
        )
