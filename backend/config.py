"""All tunable numbers live here."""

SAMPLE_RATE = 16_000      # samples per second
CHANNELS = 1              # mono
BITS_PER_SAMPLE = 16      # 2 bytes per sample

BYTES_PER_SECOND = SAMPLE_RATE * CHANNELS * BITS_PER_SAMPLE // 8   # 32,000

# Pause detection. Loudness is the RMS of one chunk of 16-bit samples.
# A chunk counts as speech if it is louder than both limits below. The second
# limit follows the loudest chunk so far, because recording volume varies a lot.
MIN_SPEECH_RMS = 10
SPEECH_PEAK_RATIO = 0.08
MIN_SPEECH_CHUNKS = 2            # ignore a single click
END_SILENCE_SECONDS = 0.7        # this much quiet ends a phrase
MAX_PHRASE_SECONDS = 12          # end the phrase even without a pause

# Send a new partial result after this much new audio.
PARTIAL_INTERVAL_SECONDS = 1.0
# Very short audio makes the model guess (even the wrong language), so wait for
# about 1 s of speech before the first partial.
MIN_PARTIAL_SPEECH_CHUNKS = 10
# After this much quiet the phrase is probably ending. Do not start a partial,
# because the final result would have to wait behind it.
PARTIAL_MAX_SILENCE_SECONDS = 0.3

# The model server (llama-server) and how long we wait for one reply.
ASR_URL = "http://127.0.0.1:8080/v1/chat/completions"
ASR_TIMEOUT_SECONDS = 60

# Upper limit for one call, so a client cannot fill the memory.
MAX_CALL_SECONDS = 120
MAX_CALL_BYTES = MAX_CALL_SECONDS * BYTES_PER_SECOND
