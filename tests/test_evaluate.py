import json

import pytest

from src import evaluate

QUESTIONS = [
    {"id": "A1", "set": "dev", "answerable": True, "question": "q", "expected": [["Chapter 2", "Undoing Things"]], "keywords": ["--amend"]},
    {"id": "A2", "set": "dev", "answerable": True, "question": "q", "expected": [["Chapter 3", "Rebasing"]], "keywords": ["rebase"]},
    {"id": "U1", "set": "dev", "answerable": False, "question": "q", "expected": [], "keywords": []},
    {"id": "U2", "set": "test", "answerable": False, "question": "q", "expected": [], "keywords": []},
]


def result(score, refused=False, text="", section="Undoing Things", chapter="Chapter 2: Git Basics", cited=True):
    return {"top_score": score, "llm_refused": refused, "reason": "", "answer": text,
            "cited": [{"chapter": chapter, "section": section}] if cited else [],
            "retrieved": [{"id": "x", "chapter": chapter, "section": section, "score": score}]}


RAW = {
    "A1": result(0.80, text="Use git commit --amend [1]"),
    "A2": result(0.70, text="Something unrelated [1]", section="Rebasing", chapter="Chapter 3: Git Branching"),
    "U1": result(0.45, refused=True),
    "U2": result(0.62, text="An invented answer [1]"),
}


def test_expected_section_matching_uses_the_chapter_number():
    assert evaluate.in_expected("Chapter 2: Git Basics", "Undoing Things", [["Chapter 2", "Undoing Things"]])
    assert not evaluate.in_expected("Chapter 20: Other", "Undoing Things", [["Chapter 2", "Undoing Things"]])
    assert not evaluate.in_expected("Chapter 2: Git Basics", "Tagging", [["Chapter 2", "Undoing Things"]])


def test_judging_at_a_given_cutoff():
    items = {i["id"]: i for i in evaluate.judge_all(QUESTIONS, RAW, 0.6)}
    assert items["A1"]["ok"]                                   # right section, keyword found
    assert items["A2"]["citation_ok"] and not items["A2"]["ok"]   # right section but the keyword is missing
    assert items["U1"]["ok"]                                   # refused
    assert not items["U2"]["ok"]                               # answered something it should not have


def test_a_higher_cutoff_blocks_the_bad_answer():
    items = {i["id"]: i for i in evaluate.judge_all(QUESTIONS, RAW, 0.65)}
    assert items["U2"]["ok"] and "cutoff" in evaluate.judge(QUESTIONS[1], result(0.5, text="x"), 0.65)["why"]


def test_summary_numbers():
    s = evaluate.summarise(evaluate.judge_all(QUESTIONS, RAW, 0.6))
    assert s["answerable_questions"] == 2 and s["unanswerable_questions"] == 2
    assert s["retrieval_hit_at_5"] == 1.0 and s["answer_rate"] == 1.0
    assert s["auto_correct_of_answerable"] == 0.5 and s["correct_refusal_of_unanswerable"] == 0.5


def test_suggested_cutoff_comes_from_dev_questions_only():
    t, score = evaluate.suggest_threshold(QUESTIONS, RAW)
    assert 0.45 < t <= 0.70            # refuses U1 (0.45) and still answers A1 (0.80)
    assert score >= 0.75


def test_report_writes_files_and_needs_no_api(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(evaluate, "QUESTIONS", tmp_path / "q.json")
    monkeypatch.setattr(evaluate, "RAW", tmp_path / "raw.json")
    monkeypatch.setattr(evaluate, "CSV_FILE", tmp_path / "out.csv")
    monkeypatch.setattr(evaluate, "SUMMARY", tmp_path / "sum.json")
    json.dump(QUESTIONS, open(tmp_path / "q.json", "w"))
    json.dump(RAW, open(tmp_path / "raw.json", "w"))
    evaluate.report(0.6)
    out = capsys.readouterr().out
    assert "Score cutoff used: 0.6" in out and "TEST questions" in out
    assert json.load(open(tmp_path / "sum.json"))["cutoff_used"] == 0.6
    assert (tmp_path / "out.csv").read_text(encoding="utf-8-sig").startswith("id,set,answerable")


def test_answers_you_typed_into_the_csv_survive_a_new_report(tmp_path, monkeypatch):
    for name, file in [("QUESTIONS", "q.json"), ("RAW", "raw.json"), ("CSV_FILE", "out.csv"), ("SUMMARY", "sum.json")]:
        monkeypatch.setattr(evaluate, name, tmp_path / file)
    json.dump(QUESTIONS, open(tmp_path / "q.json", "w"))
    json.dump(RAW, open(tmp_path / "raw.json", "w"))
    evaluate.report(0.6)

    import csv
    with open(tmp_path / "out.csv", newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    rows[1][-2], rows[1][-1] = "yes", "checked against the book"          # a person fills in the first row
    with open(tmp_path / "out.csv", "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)

    evaluate.report(0.65)                                                  # run the report again
    with open(tmp_path / "out.csv", newline="", encoding="utf-8-sig") as f:
        again = list(csv.reader(f))
    assert again[1][-2:] == ["yes", "checked against the book"]


def test_the_hard_set_is_reported_apart_and_left_out_of_all(tmp_path, monkeypatch, capsys):
    for name, file in [("QUESTIONS", "q.json"), ("RAW", "raw.json"), ("CSV_FILE", "out.csv"), ("SUMMARY", "sum.json")]:
        monkeypatch.setattr(evaluate, name, tmp_path / file)
    hard = {"id": "H1", "set": "hard", "answerable": True, "question": "q", "expected": [["Chapter 2", "Undoing Things"]],
            "keywords": ["--amend"]}
    json.dump(QUESTIONS + [hard], open(tmp_path / "q.json", "w"))
    json.dump({**RAW, "H1": result(0.8, text="use --amend [1]")}, open(tmp_path / "raw.json", "w"))
    evaluate.report(0.6)
    saved = json.load(open(tmp_path / "sum.json"))
    assert saved["hard"]["answerable_questions"] == 1
    assert saved["all"]["answerable_questions"] == 2          # the hard question is not counted here
    assert "HARD questions" in capsys.readouterr().out