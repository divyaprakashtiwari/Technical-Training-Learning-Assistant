"""Small helpers for showing answers on the page."""
import csv
import re
from pathlib import Path

SUPER = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def superscript(n):
    return str(n).translate(SUPER)


def mark_citations(text):
    """Turn [1] or [2, 3] into small raised numbers that sit against the word before them."""
    def fix(match):
        numbers = re.findall(r"\d+", match.group(1))
        return "·".join(superscript(n) for n in numbers)
    return re.sub(r"[ \t]*\[(\d+(?:\s*,\s*\d+)*)\]", fix, text)


def chapters_of(sections):
    seen = []
    for chapter, _, _ in sections:
        if chapter not in seen:
            seen.append(chapter)
    return seen


def sections_of(sections, chapter):
    return [section for ch, section, _ in sections if ch == chapter]


def count_from_rate(rate, total):
    return round(rate * total) if rate is not None else 0


def human_summary(path):
    """Count the yes/no marks typed into the evaluation CSV by hand. Returns None if there are none."""
    path = Path(path)
    if not path.exists():
        return None
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    try:
        header = rows[0]
        mark_col = next(i for i, h in enumerate(header) if h.startswith("human_correct"))
        decision_col, set_col = header.index("decision"), header.index("set")
    except (IndexError, StopIteration, ValueError):
        return None

    counts = {"answered_main": [0, 0], "answered_hard": [0, 0], "refused_main": [0, 0], "refused_hard": [0, 0]}
    for r in rows[1:]:
        if len(r) <= mark_col:
            continue
        mark = r[mark_col].strip().lower()
        if not (mark.startswith("yes") or mark.startswith("no")):
            continue
        kind = ("answered" if r[decision_col] == "answered" else "refused") + ("_hard" if r[set_col] == "hard" else "_main")
        counts[kind][0 if mark.startswith("yes") else 1] += 1       # [yes, no]
    return counts if any(sum(v) for v in counts.values()) else None