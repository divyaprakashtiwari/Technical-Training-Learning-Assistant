"""Small helpers for showing answers on the page."""
import re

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