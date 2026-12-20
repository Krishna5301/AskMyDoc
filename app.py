from dotenv import load_dotenv
load_dotenv()

import os
import tempfile
from pathlib import Path

import streamlit as st
from src.rag_pipeline import RAGPipeline
from src.evaluator import RAGEvaluator


# ---------------------------------------------------------------------------
# API Key
#
# Locally the key comes from .env; on Streamlit Community Cloud it comes from
# the app's Secrets panel. The key is never shown in the UI or written to logs.
# ---------------------------------------------------------------------------
def _get_api_key():
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        try:
            key = st.secrets.get("OPENAI_API_KEY")
        except Exception:
            key = None
    return key


OPENAI_API_KEY = _get_api_key()

# ---------------------------------------------------------------------------
# Usage limits for the public demo
#
# The hosted app runs on the owner's OpenAI key, so each browser session gets
# a fixed budget. Limits reset when the page is reloaded.
# ---------------------------------------------------------------------------
MAX_UPLOAD_MB = 10
MAX_QUESTIONS_PER_SESSION = 20
MAX_DOCUMENTS_PER_SESSION = 5
MAX_EVAL_QUESTIONS = 5
MAX_SUITE_RUNS_PER_SESSION = 2

# Sample document so visitors can try the app without their own file.
# Source: GOV.UK "Holiday entitlement" guide, Open Government Licence v3.0.
SAMPLE_DOC_PATH = str(Path(__file__).parent / "samples" / "uk_holiday_entitlement_guide.pdf")
SAMPLE_DOC_NAME = "Sample: UK holiday entitlement guide (GOV.UK).pdf"
SAMPLE_QUESTIONS = [
    "How many days of paid holiday does someone working 3 days a week get?",
    "How much notice must a worker give to take 5 days off?",
    "Can unused leave be carried over to next year?",
    "What is the national minimum wage?",   # not in the guide: shows the "not found" behaviour
]

# ---------------------------------------------------------------------------
# Page configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="AskMyDoc",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# CSS
# ---------------------------------------------------------------------------
st.markdown("""
<style>
div[data-testid="stSidebar"] .stMarkdown p,
div[data-testid="stSidebar"] label,
div[data-testid="stSidebar"] .stSlider label {
    color: #e0e0e0 !important;
}
div[data-testid="stSidebar"] .stSlider [data-testid="stTickBarMin"],
div[data-testid="stSidebar"] .stSlider [data-testid="stTickBarMax"] {
    color: #aaaaaa !important;
}
.source-tag {
    display: inline-block;
    background: #f0ece6;
    border: 1px solid #d4cfc8;
    color: #555555;
    border-radius: 3px;
    padding: 2px 10px;
    font-size: 0.78rem;
    font-family: monospace;
    margin-top: 8px;
}
.eval-badge {
    display: inline-block;
    background: #eef4fb;
    border: 1px solid #c5d9ef;
    color: #2c5f8a;
    border-radius: 3px;
    padding: 2px 10px;
    font-size: 0.75rem;
    font-family: monospace;
    margin-top: 6px;
    margin-right: 4px;
}
.eval-badge-warn {
    background: #fdf5e8;
    border: 1px solid #e8c97a;
    color: #7a5200;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session state initialisation
# ---------------------------------------------------------------------------
defaults = {
    "messages":        [],
    "rag":             None,
    "doc_loaded":      False,
    "doc_name":        None,
    "chunk_count":     0,
    "doc_summary":     None,
    # -- Evaluation --
    "eval_mode":       False,   # Live per-query scoring toggle
    "evaluator":       None,    # RAGEvaluator instance
    "eval_test_cases": [],      # Auto-generated test cases
    "eval_results":    None,    # Aggregate scores from last suite run
    "suite_running":   False,   # Guard against double-clicks
    # -- Usage limits --
    "questions_used":  0,
    "documents_used":  0,
    "suite_runs":      0,
    "pending_prompt":  None,    # Set when a suggested question is clicked
}
for key, val in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = val


# ---------------------------------------------------------------------------
# Helper — render metric badges
# ---------------------------------------------------------------------------
def _eval_badge(label: str, value, warn_threshold: float = 0.7) -> str:
    if value is None:
        return ""
    css = "eval-badge-warn" if value < warn_threshold else "eval-badge"
    emoji = "✅" if value >= 0.8 else ("⚠️" if value >= 0.6 else "❌")
    return f'<span class="{css}">{emoji} {label}: {value:.2f}</span>'


def _render_eval_scores(scores_dict: dict):
    """Render a row of inline eval badges from a scores dict."""
    badges = ""
    for label, key in [
        ("Faithfulness",       "faithfulness"),
        ("Ans. Relevancy",     "answer_relevancy"),
        ("Ctx. Precision",     "context_precision"),
    ]:
        v = scores_dict.get(key)
        if v is not None:
            badges += _eval_badge(label, v)
    if badges:
        st.markdown(f'<div style="margin-top:4px">{badges}</div>', unsafe_allow_html=True)


def _render_sources(sources: list):
    """
    Show which excerpts were retrieved for an answer: a compact tag with their
    locations, plus an expander with the excerpt text so any claim can be
    checked against the document.
    """
    if not sources:
        return
    labels = list(dict.fromkeys(s["label"] for s in sources))  # unique, in rank order
    st.markdown(
        f'<span class="source-tag">sources retrieved: {", ".join(labels)}</span>',
        unsafe_allow_html=True,
    )
    with st.expander("Show retrieved excerpts", expanded=False):
        for i, s in enumerate(sources, 1):
            extra = " · adjacent text, added for context" if s.get("neighbour") else ""
            st.markdown(f"**{i}. {s['label']}**{extra}")
            st.caption(s["text"][:700] + ("…" if len(s["text"]) > 700 else ""))


def _metric_bar(label: str, value, help_text: str = ""):
    """Display a labelled progress bar for one metric (0-1 range)."""
    if value is None:
        st.caption(f"{label}: —")
        return
    colour = "#2e7d32" if value >= 0.8 else ("#f57c00" if value >= 0.6 else "#c62828")
    st.markdown(f"**{label}**")
    st.progress(value, text=f"{value:.3f}")
    if help_text:
        st.caption(help_text)


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("AskMyDoc")
    st.caption("Talk to your documents")
    st.divider()

    # --- Document upload ---
    st.subheader("Document")
    uploaded_file = st.file_uploader(
        f"Upload a PDF or Word (.docx) file (max {MAX_UPLOAD_MB} MB)",
        type=["pdf", "docx"],
        help="Text-based PDFs and Word files. Scanned PDFs (images only) are not supported.",
    )

    # --- Retrieval hyperparameters ---
    st.subheader("Retrieval settings")
    chunk_size = st.slider(
        "Chunk size", min_value=200, max_value=800, value=500, step=50,
        help="Characters per chunk. Smaller = finer retrieval. Larger = more context per chunk.",
    )
    top_k = st.slider(
        "Chunks per query", min_value=1, max_value=10, value=5,
        help="How many chunks are retrieved from the index per question.",
    )

    st.divider()

    # --- Process buttons ---
    process_clicked = st.button("Process document", use_container_width=True)
    sample_clicked = st.button(
        "Or try a sample document", use_container_width=True,
        help="Loads a short public UK guide on holiday entitlement (GOV.UK, Open Government Licence).",
    )

    # Treat the sample like an upload so it goes through the same checks and pipeline
    source_name = source_path = None
    if sample_clicked:
        source_name, source_path = SAMPLE_DOC_NAME, SAMPLE_DOC_PATH
    elif process_clicked and uploaded_file:
        source_name = uploaded_file.name

    if process_clicked or sample_clicked:
        if not source_name:
            st.warning("Please upload a document first.")
        elif not OPENAI_API_KEY or OPENAI_API_KEY.startswith("your"):
            st.warning("No API key found. Set OPENAI_API_KEY in your .env file (or in the app's Secrets).")
        elif not source_path and uploaded_file.size > MAX_UPLOAD_MB * 1024 * 1024:
            st.warning(f"File is larger than {MAX_UPLOAD_MB} MB. Please upload a smaller document.")
        elif st.session_state.documents_used >= MAX_DOCUMENTS_PER_SESSION:
            st.warning(
                f"Demo limit reached: {MAX_DOCUMENTS_PER_SESSION} documents per session. "
                "Reload the page to start a new session."
            )
        else:
            with st.spinner("Reading and indexing document..."):
                try:
                    st.session_state.documents_used += 1
                    rag = RAGPipeline(api_key=OPENAI_API_KEY, chunk_size=chunk_size, top_k=top_k)

                    if source_path:
                        n_chunks = rag.load_document(source_path)
                    else:
                        # Write the upload to a temporary file for the loaders,
                        # then delete it straight away.
                        suffix = Path(uploaded_file.name).suffix
                        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
                        tmp.write(uploaded_file.getbuffer())
                        tmp.flush()
                        tmp_path = tmp.name
                        tmp.close()
                        try:
                            n_chunks = rag.load_document(tmp_path)
                        finally:
                            os.unlink(tmp_path)

                    st.session_state.rag          = rag
                    st.session_state.doc_loaded   = True
                    st.session_state.doc_name     = source_name
                    st.session_state.chunk_count  = n_chunks
                    st.session_state.messages     = []
                    st.session_state.doc_summary  = None
                    # Reset evaluator when a new document is loaded
                    st.session_state.evaluator    = RAGEvaluator(llm=rag.llm, embeddings=rag.embeddings)
                    st.session_state.eval_test_cases = []
                    st.session_state.eval_results    = None

                    st.success(f"Indexed {n_chunks} chunks")

                except Exception as e:
                    st.error(f"Could not process document: {e}")

            if st.session_state.doc_loaded:
                with st.spinner("Generating document overview..."):
                    try:
                        st.session_state.doc_summary = st.session_state.rag.summarize_document()
                    except Exception:
                        st.session_state.doc_summary = None

    # --- Document stats ---
    if st.session_state.doc_loaded:
        st.divider()
        st.caption(
            f"**File:** {st.session_state.doc_name[:28]}{'...' if len(st.session_state.doc_name) > 28 else ''}  \n"
            f"**Chunks:** {st.session_state.chunk_count}  \n"
            f"**Top-k:** {st.session_state.rag.top_k}  \n"
            f"**Questions left this session:** "
            f"{max(0, MAX_QUESTIONS_PER_SESSION - st.session_state.questions_used)}"
        )
        st.divider()
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

    # --- Evaluation mode toggle (shown only when a doc is loaded) ---
    if st.session_state.doc_loaded:
        st.divider()
        st.subheader("📊 Evaluation")
        st.session_state.eval_mode = st.toggle(
            "Live scoring",
            value=st.session_state.eval_mode,
            help=(
                "When ON, each answer is scored for Faithfulness, "
                "Answer Relevancy, and Context Precision by an LLM judge. "
                "Adds several extra model calls per question, so it is off by default."
            ),
        )
        if st.session_state.eval_mode:
            st.caption("Live scores will appear below each answer.")

    # --- Footer ---
    st.divider()
    st.caption(
        "Built by Krishna Makthala  \n"
        "LangChain · OpenAI · FAISS · Streamlit  \n"
        "[github.com/Krishna5301](https://github.com/Krishna5301)"
    )


# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------
st.title("AskMyDoc")
st.caption("Ask questions about any document — answers grounded in the text")
st.divider()

# ── Empty state ──────────────────────────────────────────────────────────────
if not st.session_state.doc_loaded:
    st.info("👈 Upload a PDF or Word document from the sidebar, then click **Process document** — or click **Or try a sample document** to test it in one click.")
    st.markdown("""
    **How it works:**
    1. **Upload** — Select a PDF or Word file via the sidebar
    2. **Index** — The document is split into chunks and stored as vector embeddings (FAISS)
    3. **Retrieve** — For each question, the most relevant chunks are fetched from the index
    4. **Answer** — The model answers only from those chunks and cites where each point came from
       (page numbers for PDFs; excerpt numbers for Word files, which have no pages).
       If the document doesn't contain the answer, it says so instead of guessing.
    5. **Check** — Open *Show retrieved excerpts* under any answer to see the exact text it used.
    """)
    st.caption(
        f"Demo limits: {MAX_UPLOAD_MB} MB per file, {MAX_DOCUMENTS_PER_SESSION} documents and "
        f"{MAX_QUESTIONS_PER_SESSION} questions per session. Uploaded files are not saved by the app; "
        "their text is sent to OpenAI to generate answers. Please don't upload confidential documents."
    )

# ── Active state — document loaded ───────────────────────────────────────────
else:
    st.info(f"📄 **{st.session_state.doc_name}** — {st.session_state.chunk_count} chunks indexed")

    if st.session_state.doc_summary:
        with st.expander("Document overview", expanded=True):
            st.markdown(st.session_state.doc_summary)

    st.write("")

    # ── Chat history ──────────────────────────────────────────────────────────
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg.get("needs_clarification"):
                st.info(msg["content"])
            else:
                st.markdown(msg["content"])
                if msg.get("sources"):
                    _render_sources(msg["sources"])
                # Render live eval scores stored with this message
                if msg.get("eval_scores") and msg["role"] == "assistant":
                    _render_eval_scores(msg["eval_scores"])

    # ── Question input ────────────────────────────────────────────────────────
    limit_reached = st.session_state.questions_used >= MAX_QUESTIONS_PER_SESSION
    if limit_reached:
        st.warning(
            f"Demo limit reached: {MAX_QUESTIONS_PER_SESSION} questions per session. "
            "Reload the page to start a new session."
        )
    # Suggested questions for the sample document (shown until the first question)
    if (st.session_state.doc_name == SAMPLE_DOC_NAME and not st.session_state.messages
            and not st.session_state.pending_prompt and not limit_reached):
        st.markdown("**Try one of these, or type your own below:**")
        for i, q in enumerate(SAMPLE_QUESTIONS):
            label = q + ("  — not in the guide, so it should say so" if i == len(SAMPLE_QUESTIONS) - 1 else "")
            if st.button(label, key=f"sample_q_{i}"):
                st.session_state.pending_prompt = q
                st.rerun()

    typed = st.chat_input("Ask something about the document...", disabled=limit_reached)
    prompt = typed or st.session_state.pending_prompt
    st.session_state.pending_prompt = None

    if prompt and not limit_reached:
        st.session_state.questions_used += 1
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        with st.spinner("Searching the document..."):
            try:
                result = st.session_state.rag.query(
                    question=prompt,
                    chat_history=st.session_state.messages[:-1],
                )
                answer               = result["answer"]
                sources              = result.get("sources", [])
                needs_clarification  = result.get("needs_clarification", False)
                eval_scores          = None

                # Live evaluation (only when toggled on and the answer is substantive).
                # Scores are computed on the same excerpts the answer was built from.
                if (st.session_state.eval_mode and not needs_clarification
                        and not result.get("not_found")):
                    with st.spinner("Scoring response..."):
                        try:
                            # Score relevancy against the interpreted question, so a
                            # follow-up like "explain" is judged on what it meant.
                            score_obj = st.session_state.evaluator.score(
                                question=result.get("search_query") or prompt,
                                answer=answer,
                                contexts=result.get("contexts", []),
                            )
                            eval_scores = score_obj.to_dict()
                        except Exception:
                            eval_scores = None

                st.session_state.messages.append({
                    "role":               "assistant",
                    "content":            answer,
                    "sources":            sources,
                    "needs_clarification": needs_clarification,
                    "eval_scores":        eval_scores,
                })

                with st.chat_message("assistant"):
                    if needs_clarification:
                        st.info(answer)
                    else:
                        st.markdown(answer)
                        if sources:
                            _render_sources(sources)
                        if eval_scores:
                            _render_eval_scores(eval_scores)

            except Exception as e:
                # Drop the unanswered question so it doesn't pollute chat memory
                st.session_state.messages.pop()
                st.error(f"Something went wrong: {e}")

    # ── Evaluation Suite ─────────────────────────────────────────────────────
    # Shown below the chat area when a document is loaded.
    st.divider()
    with st.expander("📊 Evaluation Suite", expanded=False):
        st.markdown(
            "Automatically generate test questions from your document and measure "
            "the pipeline across four RAGAS-style metrics."
        )
        st.caption(
            "Note: the test questions and their reference answers are generated by the same "
            "model and scored by an LLM judge, so treat the scores as a quick health signal, "
            "not a benchmark. For a curated evaluation set with verified answer keys, see AskMyDoc v2."
        )

        suite_runs_left = MAX_SUITE_RUNS_PER_SESSION - st.session_state.suite_runs
        col_left, col_right = st.columns([2, 3])

        with col_left:
            st.markdown("**Step 1 — Generate test set**")
            n_questions = st.slider(
                "Number of test questions", min_value=2, max_value=MAX_EVAL_QUESTIONS, value=3,
                key="eval_n_questions",
            )
            gen_clicked = st.button(
                "Generate test set", key="btn_gen_testset", disabled=suite_runs_left <= 0,
            )
            if suite_runs_left <= 0:
                st.caption("Demo limit reached for evaluation runs this session.")

        with col_right:
            st.markdown("**Metric guide**")
            st.caption(
                "**Faithfulness** — Are all claims in the answer backed by the retrieved context?  \n"
                "**Answer Relevancy** — Does the answer address the question?  \n"
                "**Context Precision** — Are the retrieved chunks actually useful?  \n"
                "**Context Recall** — Does the context cover the full ground-truth answer?"
            )

        # Generate test set
        if gen_clicked and suite_runs_left > 0:
            st.session_state.suite_runs += 1
            with st.spinner(f"Generating {n_questions} test questions from the document..."):
                try:
                    cases = st.session_state.evaluator.generate_test_set(
                        vectorstore=st.session_state.rag.vectorstore,
                        n=n_questions,
                    )
                    st.session_state.eval_test_cases = cases
                    st.session_state.eval_results    = None
                    st.success(f"Generated {len(cases)} test questions.")
                except Exception as e:
                    st.error(f"Test set generation failed: {e}")

        # Show generated questions
        if st.session_state.eval_test_cases:
            st.markdown("---")
            st.markdown(f"**{len(st.session_state.eval_test_cases)} test questions ready:**")
            for i, tc in enumerate(st.session_state.eval_test_cases, 1):
                st.markdown(f"{i}. {tc.question}")

            st.markdown("---")
            st.markdown("**Step 2 — Run evaluation**")
            run_clicked = st.button(
                "▶ Run Evaluation Suite",
                key="btn_run_eval",
                type="primary",
            )

            if run_clicked:
                progress_bar  = st.progress(0, text="Starting evaluation...")
                n_total       = len(st.session_state.eval_test_cases)
                results_store = []

                # Score each test case individually to update the progress bar
                for idx, tc in enumerate(st.session_state.eval_test_cases):
                    progress_bar.progress(
                        idx / n_total,
                        text=f"Evaluating question {idx + 1} of {n_total}..."
                    )
                    try:
                        qa_result   = st.session_state.rag.query(tc.question, chat_history=[])
                        tc.answer   = qa_result.get("answer", "")
                        tc.contexts = qa_result.get("contexts", [])

                        tc.scores   = st.session_state.evaluator.score(
                            question=tc.question,
                            answer=tc.answer,
                            contexts=tc.contexts,
                            ground_truth=tc.ground_truth,
                        )
                    except Exception:
                        pass
                    results_store.append(tc)

                progress_bar.progress(1.0, text="Done!")
                st.session_state.eval_test_cases = results_store
                st.session_state.eval_results    = RAGEvaluator.aggregate(results_store)

        # Show results
        if st.session_state.eval_results:
            agg = st.session_state.eval_results
            st.markdown("---")
            st.markdown("### Results")

            # Summary metric cards
            c1, c2, c3, c4, c5 = st.columns(5)
            def _metric_card(col, label, key):
                val = agg.get(key)
                col.metric(label, f"{val:.3f}" if val is not None else "—")

            _metric_card(c1, "Faithfulness",       "faithfulness")
            _metric_card(c2, "Ans. Relevancy",      "answer_relevancy")
            _metric_card(c3, "Ctx. Precision",      "context_precision")
            _metric_card(c4, "Ctx. Recall",         "context_recall")
            _metric_card(c5, "RAGAS Score",         "ragas_score")

            # Progress bars
            st.markdown("**Score breakdown:**")
            for label, key, tip in [
                ("Faithfulness",       "faithfulness",       "Proportion of answer claims supported by the retrieved context."),
                ("Answer Relevancy",   "answer_relevancy",   "How well the answer addresses the original question."),
                ("Context Precision",  "context_precision",  "Fraction of retrieved chunks that were actually useful."),
                ("Context Recall",     "context_recall",     "Fraction of ground-truth claims covered by the context."),
                ("RAGAS Score",        "ragas_score",        "Harmonic mean of all four metrics — overall pipeline health."),
            ]:
                v = agg.get(key)
                if v is not None:
                    _metric_bar(label, v, tip)

            # Per-question breakdown
            st.markdown("---")
            with st.expander("Per-question breakdown", expanded=False):
                for i, tc in enumerate(st.session_state.eval_test_cases, 1):
                    if tc.scores is None:
                        continue
                    d = tc.scores.to_dict()
                    st.markdown(f"**Q{i}:** {tc.question}")
                    cols = st.columns(5)
                    for col, (lbl, key) in zip(cols, [
                        ("Faith.", "faithfulness"),
                        ("Ans. Rel.", "answer_relevancy"),
                        ("Ctx. Prec.", "context_precision"),
                        ("Ctx. Rec.", "context_recall"),
                        ("RAGAS", "ragas_score"),
                    ]):
                        v = d.get(key)
                        col.metric(lbl, f"{v:.3f}" if v is not None else "—")

                    with st.expander(f"Q{i} answer & ground truth", expanded=False):
                        st.markdown(f"**Answer:** {tc.answer}")
                        st.markdown(f"**Ground truth:** {tc.ground_truth}")
                    st.markdown("---")
