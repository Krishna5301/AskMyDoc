from dotenv import load_dotenv
load_dotenv()  # Load environment variables from .env file (e.g., OPENAI_API_KEY)

import os
import tempfile
from pathlib import Path

import streamlit as st
from src.rag_pipeline import RAGPipeline  # Core RAG logic: chunking, embedding, retrieval
from src.utils import format_sources       # Helper to format source citations

# ---------------------------------------------------------------------------
# API Key
# Loaded from .env file via load_dotenv() above.
# Replace with your actual key if not using a .env file.
# ---------------------------------------------------------------------------
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
# ---------------------------------------------------------------------------
# Page configuration
# Sets the browser tab title, icon, and default layout for the Streamlit app.
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="AskMyDoc",
    page_icon="📄",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Minimal CSS overrides
# We only patch two things here:
#   1. Sidebar text contrast  — Streamlit's default dark sidebar makes some
#      auto-generated label colours nearly invisible; we force them to light grey.
#   2. Source citation tag    — a small inline badge shown below AI answers
#      to indicate which page(s) the answer was drawn from.
# Everything else (layout, spacing, fonts) is left to Streamlit's defaults
# so the codebase stays focused on the AI/RAG logic rather than front-end styling.
# ---------------------------------------------------------------------------
st.markdown("""
<style>
/* Fix low-contrast sidebar labels produced by Streamlit's dark theme */
div[data-testid="stSidebar"] .stMarkdown p,
div[data-testid="stSidebar"] label,
div[data-testid="stSidebar"] .stSlider label {
    color: #e0e0e0 !important;
}

/* Make slider min/max tick values readable on the dark sidebar */
div[data-testid="stSidebar"] .stSlider [data-testid="stTickBarMin"],
div[data-testid="stSidebar"] .stSlider [data-testid="stTickBarMax"] {
    color: #aaaaaa !important;
}

/* Badge shown under assistant answers to cite source page numbers */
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
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session state initialisation
# Streamlit re-runs the entire script on every user interaction, so we use
# st.session_state to persist values across those re-runs.
#
#   messages     — full chat history (list of {role, content, sources, ...} dicts)
#   rag          — the active RAGPipeline instance (holds the FAISS index)
#   doc_loaded   — flag: True once a document has been successfully indexed
#   doc_name     — original filename of the uploaded document
#   chunk_count  — number of text chunks the document was split into
#   doc_summary  — AI-generated plain-English overview of the document
# ---------------------------------------------------------------------------
defaults = {
    "messages": [],
    "rag": None,
    "doc_loaded": False,
    "doc_name": None,
    "chunk_count": 0,
    "doc_summary": None,
}
for key, val in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = val


# ---------------------------------------------------------------------------
# Sidebar — upload, settings, and document controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.title("AskMyDoc")
    st.caption("Talk to your documents")
    st.divider()

    # --- Document upload ---
    st.subheader("Document")
    uploaded_file = st.file_uploader(
        "Upload a PDF or Word file",
        type=["pdf", "docx"],
    )

    # --- Retrieval hyperparameters ---
    # These are passed directly into RAGPipeline and control chunking / retrieval behaviour.
    st.subheader("Retrieval settings")

    chunk_size = st.slider(
        "Chunk size",
        min_value=200,
        max_value=800,
        value=500,
        step=50,
        help="Number of characters per text chunk. Smaller = more precise retrieval. Larger = more surrounding context per chunk.",
    )

    top_k = st.slider(
        "Chunks per query",
        min_value=1,
        max_value=10,
        value=5,
        help="How many chunks are retrieved from the vector store for each question asked.",
    )

    st.divider()

    # --- Process button ---
    # Clicking this triggers document parsing, chunking, embedding, and FAISS indexing.
    process_clicked = st.button("Process document", use_container_width=True)

    if process_clicked:
        if not uploaded_file:
            st.warning("Please upload a document first.")

        elif not OPENAI_API_KEY or OPENAI_API_KEY == "your-api-key-here":
            st.warning(
                "No API key found. Set OPENAI_API_KEY in your .env file "
                "or replace the placeholder at the top of app.py."
            )

        else:
            with st.spinner("Reading and indexing document..."):
                try:
                    # Streamlit's UploadedFile is an in-memory buffer, not a file path.
                    # RAGPipeline expects a real path, so we write the buffer to a
                    # temporary file and pass that path instead.
                    suffix = Path(uploaded_file.name).suffix
                    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
                    tmp.write(uploaded_file.getbuffer())
                    tmp.flush()
                    tmp_path = tmp.name
                    tmp.close()

                    # Initialise the pipeline with user-chosen hyperparameters,
                    # then load + chunk + embed the document.
                    rag = RAGPipeline(
                        api_key=OPENAI_API_KEY,
                        chunk_size=chunk_size,
                        top_k=top_k,
                    )
                    n_chunks = rag.load_document(tmp_path)

                    # Clean up the temp file once the pipeline has finished with it.
                    os.unlink(tmp_path)

                    # Persist pipeline and metadata in session state so they survive re-runs.
                    st.session_state.rag = rag
                    st.session_state.doc_loaded = True
                    st.session_state.doc_name = uploaded_file.name
                    st.session_state.chunk_count = n_chunks
                    st.session_state.messages = []      # Reset chat for the new document
                    st.session_state.doc_summary = None

                    st.success(f"Indexed {n_chunks} chunks")

                except Exception as e:
                    st.error(f"Could not process document: {e}")

            # After indexing, ask the RAG pipeline to produce a high-level summary
            # of the whole document. This is shown as a collapsible overview in the main area.
            if st.session_state.doc_loaded:
                with st.spinner("Generating document overview..."):
                    try:
                        st.session_state.doc_summary = (
                            st.session_state.rag.summarize_document()
                        )
                    except Exception:
                        # Summary is non-critical; silently skip if it fails.
                        st.session_state.doc_summary = None

    # --- Document stats & conversation controls (shown only after a doc is loaded) ---
    if st.session_state.doc_loaded:
        st.divider()

        # Quick-reference stats for the currently loaded document.
        st.caption(
            f"**File:** {st.session_state.doc_name[:28]}{'...' if len(st.session_state.doc_name) > 28 else ''}  \n"
            f"**Chunks:** {st.session_state.chunk_count}  \n"
            f"**Top-k:** {top_k}"
        )
        st.divider()

        # Wipe the chat history without reloading or re-indexing the document.
        if st.button("Clear conversation", use_container_width=True):
            st.session_state.messages = []
            st.rerun()

    # --- Footer ---
    st.divider()
    st.caption(
        "Built by Krishna Makthala  \n"
        "LangChain · OpenAI · FAISS  \n"
        "[github.com/Krishna5301](https://github.com/Krishna5301)"
    )


# ---------------------------------------------------------------------------
# Main area
# ---------------------------------------------------------------------------
st.title("AskMyDoc")
st.caption("Ask questions about any document — answers grounded in the text")
st.divider()

# ── Empty state ──────────────────────────────────────────────────────────────
# Shown before any document has been uploaded and processed.
if not st.session_state.doc_loaded:
    st.info("👈 Upload a PDF or Word document from the sidebar, then click **Process document** to get started.")
    st.markdown("""
    **How it works:**
    1. **Upload** — Select a PDF or Word file via the sidebar
    2. **Index** — The document is split into chunks and stored as vector embeddings (FAISS)
    3. **Retrieve** — For each question, the most relevant chunks are fetched from the index
    4. **Answer** — GPT generates an answer grounded strictly in those retrieved chunks
    """)

# ── Active state — document loaded ───────────────────────────────────────────
else:
    # Meta bar: file name + chunk count at a glance.
    st.info(f"📄 **{st.session_state.doc_name}** — {st.session_state.chunk_count} chunks indexed")

    # Collapsible AI-generated summary of the whole document.
    if st.session_state.doc_summary:
        with st.expander("Document overview", expanded=True):
            st.markdown(st.session_state.doc_summary)

    st.write("")

    # ── Chat history ──────────────────────────────────────────────────────────
    # Replay all previous turns from session state so the conversation is visible
    # after every Streamlit re-run.
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg.get("needs_clarification"):
                # The pipeline flagged this response as a clarification request
                # (e.g. the question was too vague), so render it as an info box.
                st.info(msg["content"])
            else:
                st.markdown(msg["content"])
                if msg.get("sources"):
                    pages = ", ".join([f"p.{p}" for p in msg["sources"]])
                    st.markdown(
                        f'<span class="source-tag">source: {pages}</span>',
                        unsafe_allow_html=True,
                    )

    # ── Question input ────────────────────────────────────────────────────────
    prompt = st.chat_input("Ask something about the document...")

    if prompt:
        # Append the user turn to history and render it immediately.
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        # Query the RAG pipeline:
        #   1. Embed the question
        #   2. Retrieve top-k chunks from FAISS
        #   3. Send chunks + question to GPT to produce a grounded answer
        with st.spinner(""):
            try:
                result = st.session_state.rag.query(
                    question=prompt,
                    chat_history=st.session_state.messages[:-1],  # Exclude the turn we just added
                )

                answer = result["answer"]
                sources = result.get("source_pages", [])           # Page numbers cited by the pipeline
                needs_clarification = result.get("needs_clarification", False)

                # Persist the assistant turn in session state.
                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": sources,
                    "needs_clarification": needs_clarification,
                })

                # Render the assistant turn.
                with st.chat_message("assistant"):
                    if needs_clarification:
                        st.info(answer)
                    else:
                        st.markdown(answer)
                        if sources:
                            pages = ", ".join([f"p.{p}" for p in sources])
                            st.markdown(
                                f'<span class="source-tag">source: {pages}</span>',
                                unsafe_allow_html=True,
                            )

            except Exception as e:
                st.error(f"Something went wrong: {e}")