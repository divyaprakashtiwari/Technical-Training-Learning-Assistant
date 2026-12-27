"""Opens the real app in a test harness with a fake book and a fake model, and clicks through it."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src import llm, retrieve

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def chunk(i, section="Undoing Things"):
    return {"id": f"c{i}", "chapter": "Chapter 2: Git Basics", "section": section,
            "text": f"Passage {i}. Use `git commit --amend` to redo the last commit."}


class FakeLibrary:
    def __init__(self, score=0.8):
        self.score = score
        self.chunks = [chunk(1), chunk(2), chunk(3, "Tagging")]

    def search(self, question, k=5):
        return [{"score": self.score, "chunk": c} for c in self.chunks[:k]]

    def sections(self):
        return [("Chapter 2: Git Basics", "Undoing Things", 2), ("Chapter 2: Git Basics", "Tagging", 1)]

    def section_chunks(self, chapter, section):
        return [c for c in self.chunks if c["section"] == section]


@pytest.fixture
def app(monkeypatch):
    def start(score=0.8, reply="Amend the commit [1]. Tags are separate [2]."):
        monkeypatch.setattr(retrieve, "get_library", lambda: FakeLibrary(score))
        monkeypatch.setattr(llm, "generate", lambda *a, **kw: reply)
        return AppTest.from_file(APP, default_timeout=30).run()
    return start


def all_text(at):
    return " ".join(m.value for m in at.markdown)


def test_the_page_opens_with_four_tabs(app):
    at = app()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Ask", "Revise", "Practise", "How it was checked"]


def test_asking_shows_an_answer_with_raised_citation_numbers(app):
    at = app()
    at.text_input[0].set_value("how do I redo my last commit?")
    at.button[0].click().run()
    assert not at.exception
    text = all_text(at)
    assert "Amend the commit¹" in text and "Tags are separate²" in text
    assert "Chapter 2: Git Basics, Undoing Things" in text


def test_a_weak_question_gets_the_does_not_answer_message(app):
    at = app(score=0.2)
    at.text_input[0].set_value("what is the capital of France?")
    at.button[0].click().run()
    assert not at.exception
    assert "The book does not answer this." in all_text(at)


def test_an_api_problem_is_shown_as_an_error_not_a_crash(app, monkeypatch):
    at = app()
    def broken(*a, **kw):
        raise llm.ApiError("The free limit was reached.")
    monkeypatch.setattr(llm, "generate", broken)
    at.text_input[0].set_value("anything about git?")
    at.button[0].click().run()
    assert not at.exception
    assert any("free limit" in e.value for e in at.error)


def test_revise_writes_a_summary_for_the_chosen_section(app):
    at = app(reply="- Amend rewrites the last commit [1].")
    next(b for b in at.button if b.label == "Write the summary").click().run()
    assert not at.exception
    assert "Amend rewrites the last commit¹" in all_text(at)


def test_practise_lists_questions(app):
    reply = ('[{"question": "How do you redo the last commit?", "answer": "Use amend.", "source": 1, '
             '"quote": "Use git commit --amend to redo the last commit"}]')
    at = app(reply=reply)
    next(b for b in at.button if b.label == "Make questions").click().run()
    assert not at.exception
    assert "How do you redo the last commit?" in all_text(at)