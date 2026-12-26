import json

import faiss
import numpy as np

from src import build_index


def fake_embed(texts, task="RETRIEVAL_DOCUMENT"):
    rng = np.random.default_rng(len(texts))
    v = rng.normal(size=(len(texts), 768)).astype("float32")
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def setup(monkeypatch, tmp_path, n):
    chunks = tmp_path / "chunks.jsonl"
    with open(chunks, "w", encoding="utf-8") as f:
        for i in range(n):
            f.write(json.dumps({"id": f"c{i}", "chapter": "Chapter 1: Test", "section": "Sec", "text": f"text {i}"}) + "\n")
    monkeypatch.setattr(build_index, "CHUNKS", chunks)
    monkeypatch.setattr(build_index, "INDEX_DIR", tmp_path / "index")
    monkeypatch.setattr(build_index, "PAUSE", 0)
    monkeypatch.setattr(build_index.llm, "embed_texts", fake_embed)
    monkeypatch.setattr(build_index.llm, "_model_name", lambda name: "fake-model")


def test_index_has_one_vector_per_chunk(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, 120)
    build_index.main()
    index = faiss.read_index(str(tmp_path / "index" / "faiss.index"))
    info = json.load(open(tmp_path / "index" / "info.json"))
    assert index.ntotal == 120 and info["chunks"] == 120 and info["dim"] == 768
    assert not (tmp_path / "index" / "partial.npy").exists()


def test_it_carries_on_after_a_stop(monkeypatch, tmp_path):
    setup(monkeypatch, tmp_path, 120)
    (tmp_path / "index").mkdir()
    np.save(tmp_path / "index" / "partial.npy", fake_embed(["x"] * 50))      # 50 already done
    calls = []
    monkeypatch.setattr(build_index.llm, "embed_texts", lambda texts, task="RETRIEVAL_DOCUMENT": calls.append(len(texts)) or fake_embed(texts))
    build_index.main()
    assert calls == [50, 20]          # only the remaining 70 chunks were embedded
    assert faiss.read_index(str(tmp_path / "index" / "faiss.index")).ntotal == 120