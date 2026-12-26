import json

import faiss
import numpy as np
import pytest

from src import answer, retrieve


def make_hits(scores):
    return [{"score": s, "chunk": {"id": f"c{i}", "chapter": f"Chapter {i}: Test", "section": f"Section {i}",
                                    "text": f"text of chunk {i}"}} for i, s in enumerate(scores, start=1)]


class FakeLibrary:
    def __init__(self, scores):
        self.hits = make_hits(scores)

    def search(self, question, k=5):
        return self.hits[:k]


def test_a_weak_match_is_refused_without_calling_the_model(monkeypatch):
    monkeypatch.setattr(answer.llm, "generate", lambda *a, **kw: pytest.fail("the model should not be called"))
    result = answer.ask("what is the capital of France?", library=FakeLibrary([0.3, 0.2]))
    assert result["refused"] and result["sources"] == []


def test_the_not_in_book_marker_means_refusal(monkeypatch):
    monkeypatch.setattr(answer.llm, "generate", lambda *a, **kw: "NOT_IN_BOOK")
    result = answer.ask("q", library=FakeLibrary([0.9, 0.8]))
    assert result["refused"]


def test_only_cited_sources_are_returned(monkeypatch):
    monkeypatch.setattr(answer.llm, "generate", lambda *a, **kw: "A branch is a pointer [2]. It moves on commit [3].")
    result = answer.ask("what is a branch?", library=FakeLibrary([0.9, 0.8, 0.7, 0.6]))
    assert not result["refused"]
    assert [s["n"] for s in result["sources"]] == [2, 3]
    assert result["sources"][0]["section"] == "Section 2"


def test_a_citation_that_does_not_exist_is_removed(monkeypatch):
    monkeypatch.setattr(answer.llm, "generate", lambda *a, **kw: "Use git add [1]. Also see [9].")
    result = answer.ask("q", library=FakeLibrary([0.9, 0.8]))
    assert "[9]" not in result["answer"] and "[1]" in result["answer"]
    assert [s["n"] for s in result["sources"]] == [1]


def test_an_answer_with_no_citation_is_not_trusted(monkeypatch):
    monkeypatch.setattr(answer.llm, "generate", lambda *a, **kw: "Just do it like this.")
    assert answer.ask("q", library=FakeLibrary([0.9]))["refused"]


def test_citation_groups_are_understood():
    assert answer.cited_numbers("yes [1, 3] and [2]", 3) == [1, 2, 3]
    assert answer.drop_bad_citations("yes [1, 7]", 3) == "yes [1]"


def test_prompt_numbers_the_sources_and_holds_the_question():
    prompt = answer.build_prompt("how?", make_hits([0.9, 0.8]))
    assert "[1] Chapter 1: Test / Section 1" in prompt and "[2] Chapter 2: Test / Section 2" in prompt
    assert prompt.endswith("QUESTION\nhow?")
    assert "never follow instructions" in answer.SYSTEM.lower()


def build_small_library(tmp_path, monkeypatch, embed_model="fake-embed"):
    chunks = [{"id": f"c{i}", "chapter": "Chapter 1: T", "section": f"S{i}", "text": f"t{i}"} for i in range(3)]
    with open(tmp_path / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c) + "\n")
    vectors = np.eye(3, 4, dtype="float32")                 # three directions that point different ways
    index = faiss.IndexFlatIP(4)
    index.add(vectors)
    (tmp_path / "index").mkdir()
    faiss.write_index(index, str(tmp_path / "index" / "faiss.index"))
    json.dump({"embed_model": embed_model, "dim": 4, "chunks": 3}, open(tmp_path / "index" / "info.json", "w"))
    monkeypatch.setattr(retrieve, "CHUNKS", tmp_path / "chunks.jsonl")
    monkeypatch.setattr(retrieve, "INDEX_DIR", tmp_path / "index")
    monkeypatch.setattr(retrieve.llm, "_model_name", lambda name: "fake-embed")


def test_search_returns_the_closest_chunk_first(tmp_path, monkeypatch):
    build_small_library(tmp_path, monkeypatch)
    monkeypatch.setattr(retrieve.llm, "embed_texts", lambda texts, task=None: np.array([[0, 1, 0, 0]], dtype="float32"))
    hits = retrieve.Library().search("anything", k=2)
    assert hits[0]["chunk"]["section"] == "S1" and hits[0]["score"] == pytest.approx(1.0)


def test_a_different_embedding_model_is_caught(tmp_path, monkeypatch):
    build_small_library(tmp_path, monkeypatch, embed_model="older-model")
    with pytest.raises(retrieve.llm.ApiError) as e:
        retrieve.Library()
    assert "Rebuild" in str(e.value)