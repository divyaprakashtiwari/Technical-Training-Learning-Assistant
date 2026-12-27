"""Run the evaluation questions and work out how the assistant did.

   python -m src.evaluate run            ask every question (uses the API) and save results/eval_raw.json
   python -m src.evaluate report         work out the numbers from the saved answers (no API calls)
   python -m src.evaluate report 0.62    the same, but with a different score cutoff

The score cutoff is chosen from the "dev" questions only. The "test" questions are for reporting.
"""
import csv
import json
import sys
import time
from pathlib import Path
from statistics import median

from src import answer, llm
from src.retrieve import get_library

QUESTIONS = Path("eval/questions.json")
RAW = Path("results/eval_raw.json")
CSV_FILE = Path("results/eval_results.csv")
SUMMARY = Path("results/eval_summary.json")
HUMAN_COLUMNS = ["human_correct (fill in: yes/no)", "human_notes"]
PAUSE = 4    # seconds between questions, to stay under the free limit


def load_questions():
    with open(QUESTIONS, encoding="utf-8") as f:
        return json.load(f)


def in_expected(chapter, section, expected):
    return any(chapter.startswith(f"{c}:") and section == s for c, s in expected)


def run():
    questions = load_questions()
    raw = json.load(open(RAW, encoding="utf-8")) if RAW.exists() else {}
    library = get_library()
    answer.MIN_SCORE = 0.0       # switch the score gate off here, so we see what happens with every question
    RAW.parent.mkdir(parents=True, exist_ok=True)

    for q in questions:
        if q["id"] in raw:
            continue
        print(f"{q['id']}  {q['question']}")
        try:
            r = answer.ask(q["question"], library=library)
        except llm.ApiError as e:
            print("\nStopped:", e)
            print("Run the same command again later. It carries on from here.")
            break
        raw[q["id"]] = {
            "top_score": r["top_score"], "llm_refused": r["refused"], "reason": r["reason"], "answer": r["answer"],
            "cited": [{"chapter": s["chapter"], "section": s["section"]} for s in r["sources"]],
            "retrieved": [{"id": h["chunk"]["id"], "chapter": h["chunk"]["chapter"], "section": h["chunk"]["section"],
                           "score": h["score"]} for h in r["retrieved"]],
        }
        with open(RAW, "w", encoding="utf-8") as f:
            json.dump(raw, f, indent=2)
        time.sleep(PAUSE)
    print(f"\n{len(raw)} of {len(questions)} questions done. Now run: python -m src.evaluate report")


def judge(q, r, threshold):
    answered = r["top_score"] >= threshold and not r["llm_refused"]
    expected = q["expected"]
    retrieval_hit = any(in_expected(h["chapter"], h["section"], expected) for h in r["retrieved"])
    citation_ok = answered and any(in_expected(c["chapter"], c["section"], expected) for c in r["cited"])
    keyword_ok = answered and any(k.lower() in r["answer"].lower() for k in q["keywords"])
    if q["answerable"]:
        ok = answered and citation_ok and keyword_ok
        if not answered:
            why = "blocked by the score cutoff" if r["top_score"] < threshold else "the model said not in the book"
        elif not citation_ok:
            why = "cited the wrong section"
        elif not keyword_ok:
            why = "expected words missing from the answer"
        else:
            why = ""
    else:
        ok = not answered
        why = "" if ok else "answered a question the book cannot answer"
    return {"id": q["id"], "set": q["set"], "answerable": q["answerable"], "top_score": r["top_score"],
            "answered": answered, "retrieval_hit": retrieval_hit, "citation_ok": citation_ok,
            "keyword_ok": keyword_ok, "ok": ok, "why": why}


def judge_all(questions, raw, threshold):
    return [judge(q, raw[q["id"]], threshold) for q in questions if q["id"] in raw]


def rate(n, d):
    return round(n / d, 3) if d else None


def summarise(items):
    a = [i for i in items if i["answerable"]]
    u = [i for i in items if not i["answerable"]]
    answered = [i for i in a if i["answered"]]
    return {
        "answerable_questions": len(a), "unanswerable_questions": len(u),
        "retrieval_hit_at_5": rate(sum(i["retrieval_hit"] for i in a), len(a)),
        "answer_rate": rate(len(answered), len(a)),
        "citation_correct_of_answered": rate(sum(i["citation_ok"] for i in answered), len(answered)),
        "keywords_found_of_answered": rate(sum(i["keyword_ok"] for i in answered), len(answered)),
        "auto_correct_of_answerable": rate(sum(i["ok"] for i in a), len(a)),
        "correct_refusal_of_unanswerable": rate(sum(i["ok"] for i in u), len(u)),
    }


def suggest_threshold(questions, raw):
    """The cutoff that does best on the dev questions (answers right + refuses right, weighted equally)."""
    dev = [q for q in questions if q["set"] == "dev"]
    best, best_scores = -1, []
    for step in range(30, 91):
        t = step / 100
        s = summarise(judge_all(dev, raw, t))
        score = ((s["auto_correct_of_answerable"] or 0) + (s["correct_refusal_of_unanswerable"] or 0)) / 2
        if score > best + 1e-9:
            best, best_scores = score, [t]
        elif abs(score - best) <= 1e-9:
            best_scores.append(t)
    return median(best_scores), best


def read_human_columns():
    """The yes/no and the notes already typed into the CSV, by question id."""
    if not CSV_FILE.exists():
        return {}
    with open(CSV_FILE, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows or HUMAN_COLUMNS[0] not in rows[0]:
        return {}
    a, b = rows[0].index(HUMAN_COLUMNS[0]), rows[0].index(HUMAN_COLUMNS[1])
    return {r[0]: [r[a] if len(r) > a else "", r[b] if len(r) > b else ""] for r in rows[1:] if r}


def spread(values):
    return f"min {min(values):.3f}, median {median(values):.3f}, max {max(values):.3f}" if values else "none"


def report(threshold=None):
    questions = load_questions()
    if not RAW.exists():
        raise SystemExit("No saved answers yet. Run: python -m src.evaluate run")
    raw = json.load(open(RAW, encoding="utf-8"))
    missing = [q["id"] for q in questions if q["id"] not in raw]
    if missing:
        print("Not answered yet:", ", ".join(missing), "(run the 'run' command again)\n")

    suggested, dev_score = suggest_threshold(questions, raw)
    t = threshold if threshold is not None else answer.MIN_SCORE
    items = judge_all(questions, raw, t)

    print(f"Score cutoff used: {t}\n")
    print("id    set   type          score  decision   result")
    for i in items:
        kind = "answerable" if i["answerable"] else "unanswerable"
        decision = "answered" if i["answered"] else "refused"
        print(f"{i['id']}  {i['set']:5} {kind:13} {i['top_score']:.3f}  {decision:9}  {'ok' if i['ok'] else 'WRONG: ' + i['why']}")

    by_set = {name: summarise([i for i in items if i["set"] == name]) for name in ("dev", "test")}
    by_set["all"] = summarise([i for i in items if i["set"] != "hard"])        # the original dev + test questions
    if any(i["set"] == "hard" for i in items):
        by_set["hard"] = summarise([i for i in items if i["set"] == "hard"])   # the harder extra set, kept apart
    for name, s in by_set.items():
        print(f"\n{name.upper()} questions")
        for k, v in s.items():
            print(f"  {k}: {v}")

    a_scores = [i["top_score"] for i in items if i["answerable"]]
    u_scores = [i["top_score"] for i in items if not i["answerable"]]
    print("\nBest search score per question")
    print("  answerable:  ", spread(a_scores))
    print("  unanswerable:", spread(u_scores))
    print(f"\nBest cutoff on the dev questions: {suggested} (dev score {dev_score:.2f})")
    print("Set MIN_SCORE to that value in src/answer.py, run 'report' again and read the TEST numbers.")
    print("Do not change the cutoff again after looking at the test questions.")

    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump({"cutoff_used": t, "suggested_cutoff_from_dev": suggested, **by_set}, f, indent=2)

    kept = read_human_columns()      # whatever you already typed in the CSV is carried over, never wiped
    with open(CSV_FILE, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "set", "answerable", "question", "top_score", "decision", "auto_result", "answer",
                    "cited_sections"] + HUMAN_COLUMNS)
        by_id = {q["id"]: q for q in questions}
        for i in items:
            r = raw[i["id"]]
            w.writerow([i["id"], i["set"], i["answerable"], by_id[i["id"]]["question"], f"{i['top_score']:.3f}",
                        "answered" if i["answered"] else "refused", "ok" if i["ok"] else i["why"],
                        r["answer"] if i["answered"] else "", "; ".join(f"{c['chapter']} / {c['section']}" for c in r["cited"]),
                        *kept.get(i["id"], ["", ""])])
    print(f"\nSaved {SUMMARY} and {CSV_FILE}")


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if command == "run":
            run()
        elif command == "report":
            report(float(sys.argv[2]) if len(sys.argv) > 2 else None)
        else:
            raise SystemExit(__doc__)
    except llm.ApiError as e:
        raise SystemExit(f"Problem: {e}")