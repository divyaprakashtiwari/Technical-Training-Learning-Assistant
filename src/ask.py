"""Try the assistant from the terminal.

   python -m src.ask "How do I undo my last commit?"
"""
import sys

from src import llm
from src.answer import ask, MIN_SCORE

if len(sys.argv) < 2:
    raise SystemExit('Give a question, for example: python -m src.ask "What is a branch?"')

try:
    result = ask(" ".join(sys.argv[1:]))
except llm.ApiError as e:
    raise SystemExit(f"Problem: {e}")

print("\nWhat the search found (score, section):")
for hit in result["retrieved"]:
    print(f"  {hit['score']:.3f}  {hit['chunk']['chapter']} / {hit['chunk']['section']}")
print(f"(answers are only attempted when the best score is at least {MIN_SCORE})")

if result["refused"]:
    print("\nNo answer:", result["reason"])
else:
    print("\n" + result["answer"])
    print("\nSources used:")
    for s in result["sources"]:
        print(f"  [{s['n']}] {s['chapter']} / {s['section']}")