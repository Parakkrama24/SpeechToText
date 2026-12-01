"""Audio format checks and conversion."""
import io
import wave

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
