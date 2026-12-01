"""Download a few FLEURS test clips (with reference text) for en, zh and id.

FLEURS ships each split as one large .tar.gz. We read it as a stream and stop
as soon as we have enough clips, so only a small part is downloaded.
"""
import csv
import io
import json
import subprocess
import tarfile
import urllib.request
from pathlib import Path

BASE_URL = "https://huggingface.co/datasets/google/fleurs/resolve/main/data"
LANGUAGES = {"en": "en_us", "zh": "cmn_hans_cn", "id": "id_id"}
CLIPS_PER_LANGUAGE = 3
SAMPLES_DIR = Path(__file__).resolve().parent.parent / "samples"


def load_references(config: str) -> dict[str, str]:
    """Return {wav file name: reference text} from the split's TSV file."""
    with urllib.request.urlopen(f"{BASE_URL}/{config}/test.tsv", timeout=60) as response:
        text = response.read().decode("utf-8")
    # Columns: id, file name, raw text, normalised text, ... (no header row).
    # QUOTE_NONE: quotation marks in sentences are ordinary characters.
    rows = csv.reader(io.StringIO(text), delimiter="\t", quoting=csv.QUOTE_NONE)
    return {row[1]: row[2] for row in rows}


def convert_to_pcm16(source: bytes, target: Path) -> None:
    """Write 16 kHz mono 16-bit PCM WAV, whatever format the source uses."""
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-i", "pipe:0",
         "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(target)],
        input=source,
        check=True,
    )


def fetch_language(short: str, config: str) -> dict[str, str]:
    references = load_references(config)
    saved: dict[str, str] = {}
    url = f"{BASE_URL}/{config}/audio/test.tar.gz"
    with urllib.request.urlopen(url, timeout=60) as response:
        # "r|gz" reads front to back without seeking, so it works on a stream.
        with tarfile.open(fileobj=response, mode="r|gz") as archive:
            for member in archive:
                name = Path(member.name).name
                if not member.isfile() or name not in references:
                    continue
                target = SAMPLES_DIR / f"{short}_{len(saved) + 1}.wav"
                convert_to_pcm16(archive.extractfile(member).read(), target)
                saved[target.name] = references[name]
                print(f"saved {target.name} ({target.stat().st_size // 1024} KB)")
                if len(saved) == CLIPS_PER_LANGUAGE:
                    break
    return saved


def fetch_with_retries(short: str, config: str, attempts: int = 5) -> dict[str, str]:
    """A slow network can time out part-way, so try the language again."""
    for attempt in range(1, attempts + 1):
        try:
            return fetch_language(short, config)
        except OSError as error:  # timeouts and connection errors
            print(f"{short}: attempt {attempt} failed ({error})")
    raise SystemExit(f"could not download samples for {short}")


def main() -> None:
    SAMPLES_DIR.mkdir(exist_ok=True)
    references: dict[str, str] = {}
    for short, config in LANGUAGES.items():
        references.update(fetch_with_retries(short, config))
    path = SAMPLES_DIR / "references.json"
    path.write_text(json.dumps(references, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
