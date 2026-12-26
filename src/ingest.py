"""Turn the Pro Git source files (AsciiDoc) into small chunks of plain text.

Run it from the project folder:   python -m src.ingest
It reads data/raw/ and writes data/processed/chunks.jsonl
"""
import json
import re
from pathlib import Path

RAW_DIR = Path("data/raw")
OUT_FILE = Path("data/processed/chunks.jsonl")

MAX_CHARS = 1200      # a chunk is about this long
OVERLAP_CHARS = 300   # the last block of a chunk is repeated in the next one if it is shorter than this
MIN_CHARS = 80        # anything smaller gets glued onto the chunk before it


def find_book_root():
    # the zip from GitHub unpacks into a folder like progit2-main, so look for chapter 1
    hits = list(RAW_DIR.rglob("ch01-getting-started.asc"))
    if not hits:
        raise SystemExit("Could not find the Pro Git files. Unzip the GitHub download into data/raw/ first.")
    return hits[0].parent


def read_with_includes(path, root, depth=0):
    text = path.read_text(encoding="utf-8")
    if depth > 5:
        return text

    def fill(match):
        target = root / match.group(1)
        return read_with_includes(target, root, depth + 1) if target.exists() else ""

    return re.sub(r"^include::(.+?)\[\]\s*$", fill, text, flags=re.M)


def clean_text_line(s):
    s = re.sub(r"\(\(\(.*?\)\)\)", "", s)                  # index entries
    s = re.sub(r"\[\[[^\]]*\]\]", "", s)                    # anchors in the middle of a line
    s = re.sub(r"<<[^>,]*,([^>]*)>>", r"\1", s)            # cross reference that has a label
    s = re.sub(r"<<[^>]*>>", "", s)                        # cross reference without one
    s = re.sub(r"link:(\S+?)\[(.*?)\]", r"\2 (\1)", s)     # links
    s = s.replace('"`', '"').replace('`"', '"').replace("'`", "'").replace("`'", "'")
    return s.rstrip()


def is_noise(line):
    # lines that only matter to the AsciiDoc tool, not to a reader
    if re.match(r"^:[\w-]+:", line):
        return True
    if re.match(r"^(ifdef|ifndef|endif|ifeval)::", line):
        return True
    if re.match(r"^\[\[.*\]\]$", line) or re.match(r"^\[[^\]]*\]$", line):
        return True
    if line.startswith("image::"):
        return True
    if re.match(r"^\.[^\s.]", line):          # a block title such as ".A simple commit history"
        return True
    if re.match(r"^(={4}|\*{4}|_{4})$", line):  # block delimiters
        return True
    return False


def parse_sections(text):
    """Split one chapter into sections. Returns (chapter_title, [(section_title, [blocks]), ...])."""
    chapter_title = ""
    sections = []
    blocks = None
    para = ""
    code = None
    fence = None          # the exact line that opened the current code block

    def flush_para():
        nonlocal para
        if para.strip() and blocks is not None:
            blocks.append(para.strip())
        para = ""

    for raw in text.splitlines():
        if code is not None:                               # inside a code block
            if raw.strip() == fence:                       # only the same kind of line closes it
                if blocks is not None and any(l.strip() for l in code):
                    blocks.append("```\n" + "\n".join(code).rstrip() + "\n```")
                code = None
            else:
                code.append(re.sub(r"\s+<\d+>\s*$", "", raw))   # drop callout markers
            continue

        if re.match(r"^(-{4,}|\.{4,})$", raw.strip()):
            flush_para()
            code, fence = [], raw.strip()
            continue

        heading = re.match(r"^(={2,5})\s+(\S.*)$", raw)
        if heading:
            flush_para()
            level, title = len(heading.group(1)), clean_text_line(heading.group(2))
            if level == 2:
                chapter_title = chapter_title or title
            elif level == 3:
                blocks = []
                sections.append((title, blocks))
            elif blocks is not None:
                blocks.append("## " + title)
            continue

        if not raw.strip():
            flush_para()
            continue
        if is_noise(raw):
            continue

        line = clean_text_line(raw)
        if not line.strip():
            continue
        if not para:
            para = line
        elif re.match(r"^(\*+|\.+|-)\s", line):            # list item starts on a new line
            para += "\n" + line
        else:
            para += " " + line

    flush_para()
    return chapter_title, sections


def split_big_block(block):
    if len(block) <= MAX_CHARS * 1.5:
        return [block]
    is_code = block.startswith("```")
    lines = block.split("\n")
    if is_code:
        lines = lines[1:-1]                      # take the fences off, put them back on each piece
    pieces, current = [], ""
    for line in lines:
        if current and len(current) + len(line) > MAX_CHARS:
            pieces.append(current)
            current = ""
        current += line + "\n"
    if current.strip():
        pieces.append(current)
    if is_code:
        return ["```\n" + p.rstrip() + "\n```" for p in pieces]
    return [p.rstrip() for p in pieces]


def make_chunks(blocks):
    """Group the blocks of one section into chunks of roughly MAX_CHARS."""
    flat = []
    for b in blocks:
        flat.extend(split_big_block(b))

    chunks, current = [], []

    def size(parts):
        return sum(len(p) for p in parts) + 2 * len(parts)

    for b in flat:
        if current and size(current) + len(b) > MAX_CHARS:
            carry = []
            if current[-1].startswith("## "):               # never leave a heading alone at the end
                carry = [current.pop()]
            elif len(current[-1]) < OVERLAP_CHARS and len(current) > 1:
                carry = [current[-1]]
            if current:
                chunks.append("\n\n".join(current))
            current = carry
        current.append(b)

    if current:
        chunks.append("\n\n".join(current))

    # glue tiny leftovers onto the previous chunk
    merged = []
    for c in chunks:
        if merged and len(c) < MIN_CHARS:
            merged[-1] += "\n\n" + c
        else:
            merged.append(c)
    return merged


def chapter_label(path):
    m = re.match(r"ch(\d\d)-", path.name)
    if m:
        return "Chapter " + str(int(m.group(1)))
    return "Appendix " + path.name[0]


def main():
    root = find_book_root()
    files = sorted(root.glob("ch[0-9][0-9]-*.asc")) + sorted(root.glob("[ABC]-*.asc"))
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    count, n_sections, lengths = 0, 0, []
    with open(OUT_FILE, "w", encoding="utf-8") as out:
        for path in files:
            label = chapter_label(path)
            chapter_title, sections = parse_sections(read_with_includes(path, root))
            for s_idx, (section_title, blocks) in enumerate(sections, start=1):
                n_sections += 1
                for k, text in enumerate(make_chunks(blocks), start=1):
                    row = {
                        "id": f"{label.replace(' ', '').lower()}-s{s_idx}-c{k}",
                        "chapter": f"{label}: {chapter_title}",
                        "section": section_title,
                        "text": text,
                    }
                    out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    lengths.append(len(text))
                    count += 1

    print(f"{len(files)} chapter files, {n_sections} sections, {count} chunks")
    print(f"chunk length: average {sum(lengths) // len(lengths)}, shortest {min(lengths)}, longest {max(lengths)}")
    print("written to", OUT_FILE)


if __name__ == "__main__":
    main()