"""Check that your key and the two model names in .env work.

Run it from the project folder:   python -m src.check_api
"""
from src import llm

try:
    print("Testing the embedding model...")
    v = llm.embed_texts(["How do I undo my last commit?"], task="RETRIEVAL_QUERY")
    print("  OK, got a vector with", v.shape[1], "numbers")

    print("Testing the text model...")
    answer = llm.generate("In one short sentence, what is a git branch?")
    print("  OK, the model said:", answer)
except llm.ApiError as e:
    print("\nProblem:", e)