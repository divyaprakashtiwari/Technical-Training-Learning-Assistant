import json

import pytest

from src import study


def chunk(i, section="Sec", text=None):
    return {"id": f"c{i}", "chapter": "Chapter 1: T", "section": section,
            "text": text or f"Chunk {i} says that git stash saves your dirty working directory."}


class FakeLibrary:
    def __init__(self, chunks, score=0.9):
        self.chunks, self.score = chunks, score

    def search(self, topic, k=5):
        return [{"score": self.score, "chunk": c} for c in self.chunks[:k]]

    def section_chunks(self, chapter, section):
        return [c for c in self.chunks if c["section"] == section]


def say(monkeypatch, reply):
    monkeypatch.setattr(study.llm, "generate", lambda *a, **kw: reply)


def test_revise_a_section_keeps_only_cited_sources(monkeypatch):
    say(monkeypatch, "- Stash saves work [1].\n- It can be reapplied [2]. See [9].")
    lib = FakeLibrary([chunk(1), chunk(2), chunk(3)])
    r = study.revise(lib, chapter="Chapter 1: T", section="Sec")
    assert not r["refused"] and [s["n"] for s in r["sources"]] == [1, 2]
    assert "[9]" not in r["summary"] and not r["partial"]


def test_a_long_section_is_sampled_across_its_length(monkeypatch):
    say(monkeypatch, "- point [1]")
    lib = FakeLibrary([chunk(i) for i in range(30)])
    title, hits, partial = study.gather(lib, chapter="Chapter 1: T", section="Sec")
    assert partial and len(hits) == study.MAX_CHUNKS
    ids = [h["chunk"]["id"] for h in hits]
    assert ids[0] == "c0" and ids[-1] in ("c27", "c28", "c29")


def test_a_weak_topic_is_refused_without_calling_the_model(monkeypatch):
    monkeypatch.setattr(study.llm, "generate", lambda *a, **kw: pytest.fail("should not be called"))
    assert study.revise(FakeLibrary([chunk(1)], score=0.2), topic="pizza")["refused"]
    assert study.practice(FakeLibrary([chunk(1)], score=0.2), topic="pizza")["refused"]


def test_a_summary_without_citations_is_not_trusted(monkeypatch):
    say(monkeypatch, "- stash is useful")
    assert study.revise(FakeLibrary([chunk(1)]), topic="stash")["refused"]


def test_practice_keeps_only_questions_that_check_out(monkeypatch):
    questions = [
        {"question": "What does git stash do?", "answer": "It saves your dirty working directory.",
         "source": 1, "quote": "git stash saves your dirty working directory"},
        {"question": "Bad source number?", "answer": "x", "source": 7, "quote": "git stash saves your dirty working directory"},
        {"question": "Invented quote?", "answer": "x", "source": 1, "quote": "stash deletes every remote branch forever"},
        {"question": "Quote too short?", "answer": "x", "source": 1, "quote": "git stash"},
        {"question": "", "answer": "x", "source": 1, "quote": "git stash saves your dirty working directory"},
        {"answer": "no question key", "source": 1},
    ]
    say(monkeypatch, "```json\n" + json.dumps(questions) + "\n```")
    r = study.practice(FakeLibrary([chunk(1), chunk(2)]), n=5, topic="stash")
    assert not r["refused"]
    assert [q["question"] for q in r["questions"]] == ["What does git stash do?"]
    assert r["dropped"] == 5 and [s["n"] for s in r["sources"]] == [1]


def test_practice_accepts_a_wrapped_list_and_limits_the_count(monkeypatch):
    qs = [{"question": f"Q{i}?", "answer": "a", "source": 1, "quote": "git stash saves your dirty working directory"}
          for i in range(8)]
    say(monkeypatch, json.dumps({"questions": qs}))
    assert len(study.practice(FakeLibrary([chunk(1)]), n=3, topic="stash")["questions"]) == 3


def test_practice_refuses_when_nothing_can_be_checked(monkeypatch):
    say(monkeypatch, "this is not json")
    assert study.practice(FakeLibrary([chunk(1)]), topic="stash")["refused"]


def test_quote_matching_ignores_case_and_punctuation():
    source = "Use `git stash` to save your dirty working directory, then switch branches."
    assert study.quote_in_source("Git stash to SAVE your dirty working directory", source)
    assert not study.quote_in_source("save your clean working directory", source)


def test_json_mode_is_sent_to_google(monkeypatch):
    from unittest import mock
    from src import llm
    monkeypatch.setenv("GEMINI_API_KEY", "k"); monkeypatch.setenv("LLM_MODEL", "m")
    reply = mock.Mock(status_code=200); reply.json.return_value = {"candidates": [{"content": {"parts": [{"text": "[]"}]}}]}
    with mock.patch("requests.post", return_value=reply) as post:
        llm.generate("hi", json_mode=True)
    assert post.call_args.kwargs["json"]["generationConfig"]["responseMimeType"] == "application/json"