"""Try the study modes from the terminal.

   python -m src.try_study sections                list every section with a number
   python -m src.try_study revise "git stash"
   python -m src.try_study practice "git stash"
   python -m src.try_study revise-section 25       use a number from the list
   python -m src.try_study practice-section 25
"""
import sys

from src import llm
from src.retrieve import get_library
from src.study import practice, revise

USAGE = __doc__


def show(result):
    if result["refused"]:
        print("\nNo result:", result["reason"])
        return
    print("\n" + result["title"])
    if result.get("summary"):
        print("\n" + result["summary"])
    for i, q in enumerate(result.get("questions", []), start=1):
        print(f"\nQ{i}. {q['question']}\n    Answer: {q['answer']}\n    Source [{q['source']}], quote: \"{q['quote']}\"")
    if result.get("dropped"):
        print(f"\n({result['dropped']} question(s) dropped because their quote was not in the cited passage)")
    if result.get("partial"):
        print("\n(this section is long, so only spread-out parts of it were used)")
    print("\nSources used:")
    for s in result["sources"]:
        print(f"  [{s['n']}] {s['chapter']} / {s['section']}")


if len(sys.argv) < 2:
    raise SystemExit(USAGE)

command, rest = sys.argv[1], " ".join(sys.argv[2:])
try:
    library = get_library()
    sections = library.sections()
    if command == "sections":
        for i, (chapter, section, n) in enumerate(sections, start=1):
            print(f"{i:3}. {chapter} / {section} ({n} chunks)")
    elif command in ("revise", "practice") and rest:
        show((revise if command == "revise" else practice)(library, topic=rest))
    elif command in ("revise-section", "practice-section") and rest.isdigit():
        chapter, section, _ = sections[int(rest) - 1]
        run = revise if command == "revise-section" else practice
        show(run(library, chapter=chapter, section=section))
    else:
        raise SystemExit(USAGE)
except llm.ApiError as e:
    raise SystemExit(f"Problem: {e}")