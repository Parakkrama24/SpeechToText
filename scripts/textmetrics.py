"""Accuracy: word error rate (English, Indonesian) and character error rate (Chinese).

Error rate = (substitutions + deletions + insertions) / words in the reference.
Both texts are normalised first, so spelling of punctuation or numbers does not
count as a mistake.
"""
import re
import unicodedata

DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
          "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
UNITS = {"十": 10, "百": 100, "千": 1000}
NUMERAL_RUN = re.compile("[零〇一二两三四五六七八九十百千]+")


def numeral_to_digits(match: re.Match) -> str:
    """二零一一 -> 2011 (digit by digit), 十五 -> 15 (with units)."""
    run = match.group()
    if not any(c in UNITS for c in run):
        return "".join(str(DIGITS[c]) for c in run)
    total = current = 0
    for c in run:
        if c in DIGITS:
            current = DIGITS[c]
        else:
            total += (current or 1) * UNITS[c]
            current = 0
    return str(total + current)


def normalise(text: str, language: str) -> list[str]:
    """Return words (English, Indonesian) or single characters (Chinese)."""
    text = unicodedata.normalize("NFKC", text).lower()
    if language == "zh":
        text = NUMERAL_RUN.sub(numeral_to_digits, text)
    # Punctuation and symbols become spaces, so "Tim-tim" equals "Tim tim".
    text = "".join(" " if unicodedata.category(c)[0] in "PS" else c for c in text)
    words = text.split()
    return list("".join(words)) if language == "zh" else words


def edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    """Fewest insertions, deletions and replacements that turn one list into the other."""
    previous = list(range(len(hypothesis) + 1))
    for i, ref_item in enumerate(reference, 1):
        current = [i]
        for j, hyp_item in enumerate(hypothesis, 1):
            current.append(min(
                previous[j] + 1,                          # deletion
                current[j - 1] + 1,                       # insertion
                previous[j - 1] + (ref_item != hyp_item), # replacement (or match)
            ))
        previous = current
    return previous[-1]


if __name__ == "__main__":   # quick self-check:  python scripts/textmetrics.py
    assert normalise("桥下垂直净空十五米。", "zh") == list("桥下垂直净空15米")
    assert normalise("于二零一一年八月", "zh") == list("于2011年8月")
    assert normalise("Tim-tim virtual", "id") == ["tim", "tim", "virtual"]
    assert edit_distance("a b c".split(), "a x c d".split()) == 2
    print("textmetrics ok")
