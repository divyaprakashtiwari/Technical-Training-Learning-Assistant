"""Look up the chunks of the book that are closest to a question."""
import json
from functools import lru_cache
from pathlib import Path

import faiss

from src import llm

CHUNKS = Path("data/processed/chunks.jsonl")
INDEX_DIR = Path("data/index")


class Library:
    def __init__(self):
        index_file = INDEX_DIR / "faiss.index"
        if not index_file.exists() or not CHUNKS.exists():
            raise llm.ApiError("The index is missing. Run python -m src.ingest and then python -m src.build_index.")
        self.index = faiss.read_index(str(index_file))
        with open(CHUNKS, encoding="utf-8") as f:
            self.chunks = [json.loads(line) for line in f]
        with open(INDEX_DIR / "info.json") as f:
            info = json.load(f)

        if self.index.ntotal != len(self.chunks):
            raise llm.ApiError("The index and chunks.jsonl do not match. Delete data/index and rebuild it.")
        # vectors from two different embedding models cannot be compared, so catch that early
        if info["embed_model"] != llm._model_name("EMBED_MODEL"):
            raise llm.ApiError(f"The index was built with {info['embed_model']} but .env says "
                               f"{llm._model_name('EMBED_MODEL')}. Rebuild the index or fix .env.")

    def search(self, question, k=5):
        q = llm.embed_texts([question], task="RETRIEVAL_QUERY")
        scores, ids = self.index.search(q, k)
        return [{"score": float(s), "chunk": self.chunks[i]} for s, i in zip(scores[0], ids[0]) if i >= 0]


@lru_cache(maxsize=1)
def get_library():
    return Library()