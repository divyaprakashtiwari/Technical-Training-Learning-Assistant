import html
import json
from pathlib import Path

import streamlit as st

from src import llm
from src.answer import ask
from src.present import chapters_of, count_from_rate, human_summary, mark_citations, sections_of, superscript
from src.retrieve import get_library
from src.study import practice, revise

ROOT = Path(__file__).parent
PRIVACY = ("Your question and the matching passages are sent to Google's Gemini API (free tier). "
           "Please do not type personal information.")

st.set_page_config(page_title="Pro Git study desk", page_icon=":material/menu_book:", layout="wide")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@400;500;600&family=Literata:ital,opsz,wght@0,7..72,400;0,7..72,600;1,7..72,400&display=swap');

[data-testid="stDecoration"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"], #MainMenu, footer { display: none; }
.block-container { padding-top: 2.6rem; max-width: 1100px; }

.stApp p, .stApp li { font-family: 'Literata', Georgia, serif; font-size: 1.04rem; line-height: 1.7; }
.stApp label, .stApp button, .stApp input, .stApp [data-testid="stCaptionContainer"],
.stApp [data-baseweb="tab"] p, .stApp summary p { font-family: 'IBM Plex Sans', 'Segoe UI', sans-serif; }
.stApp code, .stApp pre { font-family: 'IBM Plex Mono', Consolas, monospace; font-size: .9em; }
.stApp h2, .stApp h3 { font-family: 'IBM Plex Sans', 'Segoe UI', sans-serif; font-weight: 600; }

.title { font-family: 'Literata', Georgia, serif; font-size: 2.3rem; font-weight: 600; margin: 0 0 .2rem; color: #1B1F2A; }
.sub { color: #4A5160; max-width: 40rem; margin: 0 0 1.4rem; }

.margin-title { font-family: 'IBM Plex Sans', sans-serif; font-size: .8rem; color: #5A6172; margin: .2rem 0 .6rem; }
.note { border-left: 2px solid #1F3FBF; padding: .05rem 0 .05rem .8rem; margin: .8rem 0 .15rem;
        font-family: 'IBM Plex Sans', sans-serif; font-size: .9rem; line-height: 1.45; color: #2F3645; }
.note .n { color: #1F3FBF; font-weight: 600; margin-right: .3rem; }
.near { font-family: 'IBM Plex Sans', sans-serif; font-size: .88rem; color: #4A5160; margin: .15rem 0; }
.refusal { font-family: 'Literata', Georgia, serif; font-size: 1.15rem; font-weight: 600; margin-bottom: .3rem; }
.credit { font-family: 'IBM Plex Sans', sans-serif; font-size: .8rem; color: #5A6172; margin-top: 2.5rem; }
</style>
""", unsafe_allow_html=True)

st.markdown('<h1 class="title">Pro Git study desk</h1>', unsafe_allow_html=True)
st.markdown('<p class="sub">Ask a question about Git, revise a section, or test yourself. '
            'Everything comes from the Pro Git book, and each statement points to its passage.</p>',
            unsafe_allow_html=True)

try:
    library = get_library()
except llm.ApiError as e:
    st.error(str(e))
    st.stop()
sections = library.sections()


def margin(sources, heading="Where this comes from"):
    st.markdown(f'<p class="margin-title">{heading}</p>', unsafe_allow_html=True)
    for s in sources:
        label = html.escape(f"{s['chapter']}, {s['section']}")
        st.markdown(f'<div class="note"><span class="n">{superscript(s["n"])}</span>{label}</div>',
                    unsafe_allow_html=True)
        with st.expander("Read the passage"):
            st.markdown(s["text"])


def nothing_found(result):
    left, right = st.columns([5, 3], gap="large")
    with left:
        st.markdown('<p class="refusal">The book does not answer this.</p>', unsafe_allow_html=True)
        if not result["reason"].startswith("The book does not seem"):
            st.write(result["reason"])
        st.write("Try rewording the question, or pick a section from the Revise tab.")
    with right:
        near = result.get("retrieved", [])[:3]
        if near:
            st.markdown('<p class="margin-title">Closest sections (not used for an answer)</p>', unsafe_allow_html=True)
            for hit in near:
                c = hit["chunk"]
                st.markdown(f'<p class="near">{html.escape(c["chapter"])}, {html.escape(c["section"])}</p>',
                            unsafe_allow_html=True)


def chooser(prefix):
    """Pick a section of the book, or type a topic. Returns the arguments for revise() or practice()."""
    how = st.radio("Start from", ["A section of the book", "A topic I type"], horizontal=True, key=f"{prefix}_how")
    if how == "A section of the book":
        chapter = st.selectbox("Chapter", chapters_of(sections), key=f"{prefix}_chapter")
        section = st.selectbox("Section", sections_of(sections, chapter), key=f"{prefix}_section")
        return {"chapter": chapter, "section": section}
    topic = st.text_input("Topic", placeholder="For example: git stash", key=f"{prefix}_topic")
    return {"topic": topic.strip()} if topic.strip() else None


tab_ask, tab_revise, tab_practice, tab_checked = st.tabs(["Ask", "Revise", "Practise", "How it was checked"])

# ---------------------------------------------------------------- Ask
with tab_ask:
    with st.form("ask_form"):
        question = st.text_input("Your question", placeholder="For example: how do I undo my last commit?")
        asked = st.form_submit_button("Ask the book")
    st.caption(PRIVACY)

    if asked and question.strip():
        with st.spinner("Looking through the book..."):
            try:
                st.session_state["ask"] = ask(question.strip(), library=library)
            except llm.ApiError as e:
                st.session_state["ask"] = {"error": str(e)}

    result = st.session_state.get("ask")
    if result and "error" in result:
        st.error(result["error"])
    elif result and result["refused"]:
        nothing_found(result)
    elif result:
        left, right = st.columns([5, 3], gap="large")
        with left:
            st.markdown(mark_citations(result["answer"]))
        with right:
            margin(result["sources"])

# ---------------------------------------------------------------- Revise
with tab_revise:
    choice = chooser("rev")
    if st.button("Write the summary", key="rev_go") and choice:
        with st.spinner("Reading the passages..."):
            try:
                st.session_state["revise"] = revise(library, **choice)
            except llm.ApiError as e:
                st.session_state["revise"] = {"error": str(e)}

    result = st.session_state.get("revise")
    if result and "error" in result:
        st.error(result["error"])
    elif result and result["refused"]:
        st.write(result["reason"])
    elif result:
        left, right = st.columns([5, 3], gap="large")
        with left:
            st.markdown(f"### {result['title']}")
            st.markdown(mark_citations(result["summary"]))
            if result.get("partial"):
                st.caption("This section is long, so the summary uses parts spread across it, not every paragraph.")
        with right:
            margin(result["sources"])

# ---------------------------------------------------------------- Practise
with tab_practice:
    choice = chooser("pra")
    how_many = st.slider("How many questions", 3, 8, 5, key="pra_n")
    if st.button("Make questions", key="pra_go") and choice:
        with st.spinner("Writing questions from the passages..."):
            try:
                st.session_state["practice"] = practice(library, n=how_many, **choice)
            except llm.ApiError as e:
                st.session_state["practice"] = {"error": str(e)}

    result = st.session_state.get("practice")
    if result and "error" in result:
        st.error(result["error"])
    elif result and result["refused"]:
        st.write(result["reason"])
    elif result:
        left, right = st.columns([5, 3], gap="large")
        with left:
            st.markdown(f"### {result['title']}")
            for i, q in enumerate(result["questions"], start=1):
                st.markdown(f"**{i}.** {q['question']}")
                with st.expander("Show the answer"):
                    st.markdown(q["answer"] + superscript(q["source"]))
                    st.caption(f"From the book: \u201c{q['quote']}\u201d")
            if result.get("dropped"):
                st.caption(f"{result['dropped']} generated question(s) were left out because their supporting "
                           "quote could not be found in the passage.")
        with right:
            margin(result["sources"])

# ---------------------------------------------------------------- How it was checked
with tab_checked:
    st.markdown("### How it was checked")
    summary_file = ROOT / "results" / "eval_summary.json"
    if summary_file.exists():
        data = json.load(open(summary_file, encoding="utf-8"))
        t = data["test"]
        a, u = t["answerable_questions"], t["unanswerable_questions"]
        st.write(f"I wrote {data['all']['answerable_questions'] + data['all']['unanswerable_questions']} questions: "
                 f"some the book answers, and some it does not (such as GitHub Actions or Git LFS). "
                 f"I used some of them to choose a score cutoff and kept the rest for testing.")
        st.write(f"On the {a + u} test questions, the right section was among the top 5 search results for "
                 f"{count_from_rate(t['retrieval_hit_at_5'], a)} of {a} answerable questions. The assistant answered "
                 f"{count_from_rate(t['answer_rate'], a)} of {a} and cited the right section "
                 f"{count_from_rate(t['citation_correct_of_answered'], count_from_rate(t['answer_rate'], a))} times. "
                 f"It refused {count_from_rate(t['correct_refusal_of_unanswerable'], u)} of {u} questions the book "
                 f"cannot answer.")
        if "hard" in data:
            h = data["hard"]
            hn = h["answerable_questions"] + h["unanswerable_questions"]
            st.write(f"I also wrote {hn} harder questions (reworded, with typos, or needing two sections) and kept them "
                     f"apart. The assistant got {count_from_rate(h['auto_correct_of_answerable'], h['answerable_questions'])} "
                     f"of {h['answerable_questions']} answerable ones right by the automatic check and refused "
                     f"{count_from_rate(h['correct_refusal_of_unanswerable'], h['unanswerable_questions'])} of "
                     f"{h['unanswerable_questions']} that the book cannot answer.")
        hand = human_summary(ROOT / "results" / "eval_results.csv")
        if hand:
            ay, an = hand["answered_main"]
            hy, hn = hand["answered_hard"]
            st.write(f"I also read the answers by hand against the book. Of the {ay + an} answers in the main set, "
                     f"{ay} were right. Of the {hy + hn} in the harder set, {hy} were right"
                     + (", and the one that was not (a question that needed two sections) was marked correct by the "
                        "automatic check." if hn else "."))
        st.write("These numbers are rough. The set is small, I wrote the questions myself, and the check for "
                 "\u201ccorrect\u201d looks for the right section and a few expected words, so it can miss a wrong "
                 "answer. Treat it as a first test, not a guarantee.")
    else:
        st.write("The evaluation results are not in this copy yet.")
    st.write("Three things stop a made-up answer: the search score has to be high enough, the model has to say the "
             "passages answer the question, and the answer has to cite a passage that was really retrieved.")

st.markdown('<p class="credit">Text from <i>Pro Git</i> by Scott Chacon and Ben Straub, CC BY-NC-SA 3.0, '
            'git-scm.com/book/en/v2. Not for commercial use.</p>', unsafe_allow_html=True)