from src import present


def test_citations_become_raised_numbers_next_to_the_word():
    assert present.mark_citations("Use git add [1]. Then commit [2, 10].") == "Use git add¹. Then commit²·¹⁰."


def test_text_without_citations_is_unchanged():
    assert present.mark_citations("Run `git status` now.") == "Run `git status` now."


def test_chapters_and_sections_keep_book_order():
    sections = [("Chapter 1: A", "One", 2), ("Chapter 1: A", "Two", 1), ("Chapter 2: B", "Three", 4)]
    assert present.chapters_of(sections) == ["Chapter 1: A", "Chapter 2: B"]
    assert present.sections_of(sections, "Chapter 1: A") == ["One", "Two"]


def test_count_from_rate():
    assert present.count_from_rate(0.875, 8) == 7 and present.count_from_rate(None, 8) == 0