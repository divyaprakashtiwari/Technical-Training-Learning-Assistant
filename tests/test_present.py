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


def test_human_marks_are_counted_by_group(tmp_path):
    import csv
    header = ["id", "set", "answerable", "question", "top_score", "decision", "auto_result", "answer",
              "cited_sections", "human_correct (fill in: yes/no)", "human_notes"]
    def row(i, s, decision, mark):
        return [i, s, "", "q", "0.7", decision, "ok", "", "", mark, ""]
    rows = [header, row("Q1", "dev", "answered", "yes"), row("Q2", "test", "answered", "yes"),
            row("Q3", "hard", "answered", "no"), row("Q4", "hard", "answered", ""), row("Q5", "dev", "refused", "yes (correct refusal)")]
    with open(tmp_path / "e.csv", "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)
    c = present.human_summary(tmp_path / "e.csv")
    assert c["answered_main"] == [2, 0] and c["answered_hard"] == [0, 1] and c["refused_main"] == [1, 0]


def test_no_marks_or_no_file_gives_none(tmp_path):
    assert present.human_summary(tmp_path / "missing.csv") is None