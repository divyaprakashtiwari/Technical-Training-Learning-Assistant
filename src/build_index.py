"""Embed every chunk and save a FAISS index.

Run it from the project folder:   python -m src.build_index
It can be stopped and started again, it carries on where it stopped.
"""
import json
import time
from pathlib import Path

import faiss
import numpy as np

from src import llm

CHUNKS = Path("data/processed/chunks.jsonl")
INDEX_DIR = Path("data/index")
PAUSE = 2   # seconds between requests, to stay under the free per-minute limit


def load_chunks():
    if not CHUNKS.exists():
        raise SystemExit("data/processed/chunks.jsonl is missing. Run python -m src.ingest first.")
    with open(CHUNKS, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def text_to_embed(chunk):
    # the chapter and section titles help the search find the right place
    return f"{chunk['chapter']} / {chunk['section']}\n\n{chunk['text']}"


def main():
    chunks = load_chunks()
    texts = [text_to_embed(c) for c in chunks]
    INDEX_DIR.mkdir(parents=True, exist_ok=True)

    partial = INDEX_DIR / "partial.npy"
    done = np.load(partial) if partial.exists() else np.zeros((0, llm.EMBED_DIM), dtype="float32")
    if len(done) > len(texts) or done.shape[1] != llm.EMBED_DIM:
        done = np.zeros((0, llm.EMBED_DIM), dtype="float32")
    if len(done):
        print(f"Carrying on from chunk {len(done)}")

    for start in range(len(done), len(texts), llm.BATCH):
        part = llm.embed_texts(texts[start:start + llm.BATCH])
        done = np.vstack([done, part])
        np.save(partial, done)
        print(f"  embedded {len(done)} of {len(texts)}")
        if len(done) < len(texts):
            time.sleep(PAUSE)

    index = faiss.IndexFlatIP(done.shape[1])     # inner product on unit vectors = cosine similarity
    index.add(done)
    faiss.write_index(index, str(INDEX_DIR / "faiss.index"))
    info = {"embed_model": llm._model_name("EMBED_MODEL"), "dim": int(done.shape[1]), "chunks": len(chunks)}
    with open(INDEX_DIR / "info.json", "w") as f:
        json.dump(info, f)
    partial.unlink()
    print(f"Saved an index of {index.ntotal} chunks to {INDEX_DIR}")


if __name__ == "__main__":
    main()