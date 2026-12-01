"""All tunable numbers live here."""

SAMPLE_RATE = 16_000      # samples per second
CHANNELS = 1              # mono
BITS_PER_SAMPLE = 16      # 2 bytes per sample

BYTES_PER_SECOND = SAMPLE_RATE * CHANNELS * BITS_PER_SAMPLE // 8   # 32,000

# The model server (llama-server) and how long we wait for one reply.
ASR_URL = "http://127.0.0.1:8080/v1/chat/completions"
ASR_TIMEOUT_SECONDS = 60

# Upper limit for one call, so a client cannot fill the memory.
MAX_CALL_SECONDS = 120
MAX_CALL_BYTES = MAX_CALL_SECONDS * BYTES_PER_SECOND
