# Technical Training Learning Assistant

A study helper for the Pro Git book. You can ask it a question about Git, get a short revision summary of a section, or get practice questions. Every answer comes only from the book and points to the passages it used. If the book does not cover something, it says so instead of guessing.

This is my Week 3 (Generative AI, retrieval-augmented generation) project, GEN-10, for the Bleep Education internship.

Domain: EdTech
Knowledge base: Pro Git, 2nd edition, by Scott Chacon and Ben Straub
Task: question answering, summaries and practice questions with citations

## Problem statement

Answer learner questions, create revision summaries and generate practice questions, all grounded in course material and with traceable references.

## Objectives

- cut the book into passages, turn them into embeddings and keep them in a vector index
- find the most relevant passages for a question and let a language model answer only from them
- show which passages were used, and refuse when the book does not support an answer
- write revision summaries and practice questions that are also grounded in the text
- test it on at least 15 questions, including ones the book cannot answer, and check the answers by hand
- put it behind a simple Streamlit interface

## Knowledge base

Pro Git is free to read at https://git-scm.com/book/en/v2 and its source is on GitHub at https://github.com/progit/progit2. The text is licensed under Creative Commons Attribution Non Commercial Share Alike 3.0, so this project is for learning only and the book text is not stored in this repository. You download the source yourself (see "Setup").

I use the 10 chapters and 3 appendices. After cleaning, that is 101 sections and 897 passages of about 1,000 characters each.

## How it works

Indexing, done once:

1. Read the AsciiDoc files and clean them (remove index entries, anchors, image lines and other markup, keep code blocks whole).
2. Split every section into passages of about 1,200 characters. The chapter and section titles travel with each passage.
3. Turn each passage into an embedding with a Gemini embedding model (768 numbers) and store the vectors in a FAISS index.

Every time you ask something:

1. Embed the question and fetch the 5 closest passages.
2. If the best match is below a score cutoff, stop and say the book does not cover it.
3. Otherwise give the passages to a Gemini model as numbered sources and tell it to answer only from them, cite them like [1], and reply `NOT_IN_BOOK` if they do not answer the question.
4. Check the reply. A citation to a source that does not exist is removed, and an answer with no valid citation is not trusted.

Revise writes a bullet summary of a chosen section (or a typed topic). Practise writes questions as JSON, and each question must include a short quote that is checked against the passage it cites. Questions whose quote is not really in the passage are dropped.

## System architecture

```
Indexing (run once)
  Pro Git source -> clean and cut into sections -> passages (about 1,200 characters)
  -> embeddings (Gemini) -> FAISS index on disk

Each question
  question -> embedding -> 5 closest passages -> Gemini answers from numbered passages
  -> checks (score cutoff, NOT_IN_BOOK, valid citations) -> answer with sources, or "not in the book"
```

## Technology stack

Python 3.13, requests (plain HTTP calls to the Gemini API), NumPy, FAISS (faiss-cpu), python-dotenv, Streamlit, pytest. Models: a Gemini Flash-Lite text model and the gemini-embedding-001 embedding model, both through Google's free tier. The model names are set in `.env`, so they can be changed without touching the code.

## Evaluation

I wrote 33 questions: 25 in a main set and 8 harder ones kept apart.

| Set | Answerable | Not answerable | Used for |
|---|---|---|---|
| dev | 7 | 5 | choosing the score cutoff |
| test | 8 | 5 | reporting |
| hard | 6 | 2 | reporting only (reworded, typos, needs two sections, near-miss) |

Each answerable question has the section that should answer it and a few expected words. The unanswerable ones include far-off topics (the capital of France) and near misses that sound like Git but are not in the book (GitHub Actions, Git LFS, branch protection, Dependabot, GitLab CI). I checked that none of those topics appear in the book.

I also read every answer against the book by hand. I marked an answer correct only if it was right, claimed nothing the passages do not support, and its citations supported the sentences they follow.

| Group | Questions | Automatic check | Checked by hand |
|---|---|---|---|
| main, answerable | 15 | 15 correct | 15 correct |
| main, not answerable | 10 | 10 refused | 10 correct refusals |
| hard, answerable | 6 | 6 correct | 5 correct, 1 incomplete |
| hard, not answerable | 2 | 2 refused | 2 correct refusals |

What I took from it:

- The incomplete answer (Q29) was about deleting a branch locally versus on the server. The assistant explained the remote side but never said how to delete the local branch, because the search only found one of the two sections. The automatic check marked it correct, so the hand check mattered.
- Questions far from the topic score low in the search (0.48 to 0.55) and are stopped by the cutoff. Near misses score almost as high as real questions (0.61 to 0.68, against 0.69 to 0.78 for answerable ones), so the cutoff cannot separate them. It was the model's own `NOT_IN_BOOK` reply that refused them. Both layers are needed.
- The cutoff of 0.60 was chosen on the dev questions only. Many values scored equally well there, so I picked one with a margin on both sides.

## Screenshots

![Home](results/screenshots/home.png)
![Ask, with sources in the margin](results/screenshots/ask-answer.png)
![Ask, a question the book does not answer](results/screenshots/ask-refused.png)
![Revise a section](results/screenshots/revise-section.png)
![Practise](results/screenshots/practise.png)
![How it was checked](results/screenshots/how-it-was-checked.png)

## Project layout

```
app.py                     Streamlit app (Ask, Revise, Practise, How it was checked)
src/ingest.py              cleans the book and cuts it into passages
src/llm.py                 calls the Gemini API (embeddings and text), with retries
src/build_index.py         embeds the passages and builds the FAISS index
src/retrieve.py            finds the closest passages
src/answer.py              answers with citations, or refuses
src/study.py               revision summaries and practice questions
src/evaluate.py            runs and scores the evaluation questions
src/check_api.py           checks your key and model names
src/present.py             small helpers for showing answers
eval/questions.json        the 33 evaluation questions
results/                   evaluation results, hand-checked CSV, screenshots
tests/                     pytest tests (they use fake replies, no API needed)
scripts/list_models.py     lists the models your key can use
data/README.md             where the book comes from
```

## Setup

I used Python 3.13 on Windows.

```
git clone https://github.com/divyaprakashtiwari/Technical-Training-Learning-Assistant.git
cd Technical-Training-Learning-Assistant
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

On Mac or Linux, activate with `source venv/bin/activate`.

Configuration:

1. Copy `.env.example` to `.env`.
2. Create a free API key in Google AI Studio and put it after `GEMINI_API_KEY=`. Never commit `.env`.
3. Run `python scripts/list_models.py`, then fill in `LLM_MODEL` and `EMBED_MODEL` with names from its two lists. I used a Flash-Lite text model and `gemini-embedding-001`.
4. Run `python -m src.check_api` to test the key and both names.

Get the book:

1. On https://github.com/progit/progit2 click Code, then Download ZIP.
2. Unzip it into `data/raw/`.

Build the index (about 900 passages, the free limit makes this take a few minutes; it can be stopped and started again):

```
python -m src.ingest
python -m src.build_index
```

## Run

```
streamlit run app.py
```

It opens at http://localhost:8501. Questions and the matching passages are sent to Google's Gemini API, so please do not type personal information.

Tests (they use a fake book and fake replies, so no key is needed):

```
python -m pytest -v
```

Evaluation:

```
python -m src.evaluate run
python -m src.evaluate report
```

`run` asks every question and saves the raw answers. `report` works out the numbers offline and writes `results/eval_results.csv`, where the yes and no marks typed by hand are kept between runs.

## Limitations

- One book. It will not know anything that is not in Pro Git, which is the point, but it also means it is only as good as that text and its search.
- The evaluation is small (33 questions) and I wrote the questions myself, so they are probably easier than what real learners would ask. "No failures in 15 answers" is compatible with a true error rate of up to roughly 20%.
- The automatic check looks for the right section and a few expected words. It can miss a wrong answer, which is why I read every answer by hand.
- Search only fetches 5 passages. A question that needs two different sections can get an incomplete answer, as happened with Q29.
- Revise and Practise were not part of the 33-question evaluation. Practise only has the quote check. I looked at examples but did not score them systematically.
- The model runs on Google's free tier, so it needs internet, can hit rate limits, and prompts may be used by Google to improve its products.
- Model names and free limits change. The code reads them from `.env` for that reason.
- The book is licensed for non-commercial use only, so this project is too.

## Ideas for later

- retrieve more passages or search again when a question seems to need two sections
- a larger and more varied question set, ideally written by other people
- score Revise and Practise properly
- keep the conversation so a follow-up question can use the earlier one
- try a local model so nothing leaves the laptop

## Acknowledgements

Thanks to Scott Chacon and Ben Straub for Pro Git and for licensing it openly, and to Bleep Education for the project brief.

## References

- Chacon, S. and Straub, B. Pro Git, 2nd edition. https://git-scm.com/book/en/v2 (CC BY-NC-SA 3.0).
- Lewis, P. et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. NeurIPS 2020.
- Johnson, J., Douze, M. and Jegou, H. (2021). Billion-scale similarity search with GPUs. IEEE Transactions on Big Data 7(3).
- Documentation for the Gemini API, FAISS and Streamlit.
