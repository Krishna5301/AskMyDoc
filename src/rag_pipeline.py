import os
from typing import Dict, Any, List

from langchain_community.document_loaders import PyPDFLoader, Docx2txtLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings, ChatOpenAI
from langchain_community.vectorstores import FAISS
from langchain_core.prompts import ChatPromptTemplate
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain.chains.retrieval import create_retrieval_chain


# ---------------------------------------------------------------------------
# Prompt 1: Main Q&A prompt (with conversation memory)
#
# This is the core instruction set given to GPT when answering user questions.
# It tells the model:
#   - What kind of assistant it is (handles any document type)
#   - How to format responses (bullets, tables, steps, paragraphs)
#   - How to use conversation history to resolve follow-up references
#   - What to do when the document doesn't fully answer the question
#
# The three placeholders are filled at query time:
#   {chat_history} — previous turns formatted as plain text
#   {context}      — the top-k chunks retrieved from FAISS
#   {input}        — the user's current question
# ---------------------------------------------------------------------------
RAG_PROMPT = ChatPromptTemplate.from_template(
    """You are an intelligent document assistant. You can read and understand
any type of document — resumes, reports, invoices, contracts, research papers,
booking confirmations, legal documents, or anything else uploaded.

How to format your answers:
- Use bullet points for lists of facts, features, or items
- Use a markdown table if comparing multiple items or showing structured data
- Use numbered steps if describing a process or sequence
- Use short paragraphs for explanations or summaries
- Bold key terms, names, dates, and important values

If the context does not fully answer the question, say clearly what you do
know and what information is missing from the document.

Use the conversation history to understand follow-up questions and references
like "he", "she", "it", "they", "that", "the previous one".

Conversation history:
{chat_history}

Document context:
{context}

Question:
{input}

Answer:"""
)


# ---------------------------------------------------------------------------
# Prompt 2: Clarification gate
#
# Before running the full RAG chain, we first ask the model whether the
# user's question is interpretable at all. This avoids wasting tokens on
# questions that are too vague to answer meaningfully.
#
# Design decisions:
#   - The prompt is intentionally generous — short/casual questions like
#     "summarise this" or "who wrote it" are marked ANSWERABLE.
#   - CLARIFY is only triggered when the question is truly uninterpretable
#     (e.g. a single random word with no context).
#   - The model must reply in exactly one of two formats so we can parse
#     the response with a simple string check (no JSON parsing needed).
# ---------------------------------------------------------------------------
CLARIFY_PROMPT = ChatPromptTemplate.from_template(
    """You are a document assistant. A user has uploaded a document and provided an input.

Decide: does this input contain a specific request, or is it too vague to answer meaningfully?

Strict Rules for Interpretation:
- If the input is a single word (e.g., "explain", "this", "tell", "who", "what") WITHOUT a clear subject, mark it as CLARIFY.
- If the input is a vague command like "tell me more" or "explain" and there is NO specific context in the recent conversation history to refer back to, mark it as CLARIFY.
- If the input is a complete thought or asks about a specific topic found in the document (e.g., "summarise the doc", "who is the author", "explain loops"), mark it as ANSWERABLE.
- Use the conversation history: If the user said "What is a variable?" and then says "explain", that is ANSWERABLE because "explain" refers to the variable.

Conversation history:
{chat_history}

Document context (sample):
{context}

User question:
{input}

Reply with exactly one of these two formats:
ANSWERABLE
CLARIFY: <one short question asking the user to be more specific, e.g., "What would you like me to explain from the document?">"""
)


# ---------------------------------------------------------------------------
# Prompt 3: Document overview / summary (runs once on document load)
#
# After indexing, we automatically generate a structured summary of the whole
# document so the user immediately understands what they uploaded.
#
# The fixed format (type, author, purpose, topics, date, takeaway) works
# across all document types — resumes, papers, contracts, invoices, etc.
# ---------------------------------------------------------------------------
SUMMARY_PROMPT = ChatPromptTemplate.from_template(
    """You are a document analyst. Based on the content below, write a structured
overview of this document. Keep it factual and concise.

Format:

Document type: (e.g. Research Paper, Resume, Invoice, Contract, Report)
Author or subject: (person, organisation, or entity this document is about)
Purpose: (what this document is for, in one or two sentences)

Key topics:
- topic one
- topic two
- topic three
(up to six main topics or sections)

Date or period: (any relevant dates, or "Not specified")
Key takeaway: (the single most important thing to know, in one sentence)

Document content:
{context}"""
)


# ---------------------------------------------------------------------------
# RAGPipeline — the core AI engine of this project
#
# This class encapsulates the entire Retrieval-Augmented Generation workflow:
#
#   1. LOAD    — parse PDF or DOCX into LangChain Document objects
#   2. SPLIT   — cut documents into overlapping chunks for finer retrieval
#   3. EMBED   — convert chunks to vector representations (OpenAI embeddings)
#   4. INDEX   — store vectors in a FAISS in-memory index for fast similarity search
#   5. QUERY   — for each user question:
#                  a. check if the question is interpretable (clarification gate)
#                  b. retrieve the top-k most relevant chunks from FAISS
#                  c. pass chunks + question + chat history to GPT
#                  d. return the grounded answer with source page numbers
# ---------------------------------------------------------------------------
class RAGPipeline:

    def __init__(self, api_key: str, chunk_size: int = 500, top_k: int = 5):
        """
        Initialise the pipeline with user-chosen hyperparameters.

        Parameters
        ----------
        api_key    : OpenAI API key (loaded from .env via app.py)
        chunk_size : characters per chunk (controls retrieval granularity)
        top_k      : number of chunks retrieved per query
        """
        self.api_key = api_key
        self.chunk_size = chunk_size
        self.top_k = top_k
        self.vectorstore = None  # Populated by load_document()
        self.qa_chain = None     # Populated by load_document()

        # Set key in environment so LangChain's OpenAI wrappers pick it up
        os.environ["OPENAI_API_KEY"] = api_key

        # text-embedding-3-small: fast, cheap, and accurate enough for document Q&A
        self.embeddings = OpenAIEmbeddings(model="text-embedding-3-small")

        # temperature=0 ensures deterministic, factual answers (no creativity)
        self.llm = ChatOpenAI(model="gpt-3.5-turbo", temperature=0)

    # -----------------------------------------------------------------------
    # Private helpers
    # -----------------------------------------------------------------------

    @staticmethod
    def _load_file(file_path: str):
        """
        Load a PDF or DOCX file and return a list of LangChain Document objects.
        Each Document contains a page_content string and metadata (e.g. page number).
        """
        ext = os.path.splitext(file_path)[1].lower()
        if ext == ".pdf":
            return PyPDFLoader(file_path).load()
        elif ext in (".docx", ".doc"):
            return Docx2txtLoader(file_path).load()
        else:
            raise ValueError(
                f"Unsupported file type: {ext}. "
                "Please upload a PDF or Word (.docx) file."
            )

    @staticmethod
    def _format_history(messages: List[Dict]) -> str:
        """
        Convert the Streamlit session messages list into a plain-text block
        that can be injected into the prompt templates.

        Example output:
            User: what is this document about?
            Assistant: It is a resume for Krishna Makthala...
        """
        if not messages:
            return "No previous conversation."
        lines = []
        for m in messages:
            role = "User" if m["role"] == "user" else "Assistant"
            lines.append(f"{role}: {m['content']}")
        return "\n".join(lines)

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    def load_document(self, file_path: str) -> int:
        """
        Full ingestion pipeline: load → split → embed → index → build chain.
        Called once per document upload from app.py.

        Returns the number of chunks created (displayed in the sidebar).
        """
        pages = self._load_file(file_path)

        # RecursiveCharacterTextSplitter tries to split on paragraph breaks first,
        # then sentences, then words — preserving natural language boundaries.
        # 15% overlap ensures sentences at chunk edges are not lost between chunks.
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=int(self.chunk_size * 0.15),
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        chunks = splitter.split_documents(pages)

        # FAISS.from_documents embeds all chunks and builds the in-memory index.
        # This is the most compute/cost-intensive step — it calls the OpenAI
        # embeddings API once per chunk.
        self.vectorstore = FAISS.from_documents(chunks, self.embeddings)

        # Build the LangChain retrieval chain:
        #   retriever       — wraps FAISS, fetches top-k chunks by cosine similarity
        #   document_chain  — stuffs retrieved chunks into the RAG_PROMPT and calls GPT
        #   qa_chain        — wires retriever → document_chain into one callable
        retriever = self.vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": self.top_k},
        )
        document_chain = create_stuff_documents_chain(self.llm, RAG_PROMPT)
        self.qa_chain = create_retrieval_chain(retriever, document_chain)

        return len(chunks)

    def summarize_document(self) -> str:
        """
        Generate a structured plain-English overview of the loaded document.
        Called automatically after indexing and shown as a collapsible expander.

        We retrieve more chunks than usual (up to 2× top_k, max 8) using a
        broad query so the summary covers the whole document, not just one section.
        """
        if not self.vectorstore:
            raise ValueError("No document loaded. Call load_document() first.")

        retriever = self.vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": min(8, self.top_k * 2)},
        )

        # invoke() is used instead of the deprecated get_relevant_documents()
        overview_docs = retriever.invoke(
            "document overview summary type purpose author date topics"
        )
        context_text = "\n\n".join([doc.page_content for doc in overview_docs])

        # Pipe the prompt directly to the LLM (no retrieval chain needed here
        # since we already have the context text assembled above)
        summary_chain = SUMMARY_PROMPT | self.llm
        result = summary_chain.invoke({"context": context_text})
        return result.content.strip()

    def query(self, question: str, chat_history: List[Dict] = None) -> Dict[str, Any]:
        """
        Answer a user question using the RAG pipeline.

        Flow:
          1. Format chat history into plain text for prompt injection
          2. Retrieve top-k chunks for the question (used by clarification gate)
          3. Run clarification gate — if question is uninterpretable, return early
          4. Run full RAG chain — retrieve + generate grounded answer
          5. Extract source page numbers from retrieved chunk metadata
          6. Return answer, page numbers, and clarification flag

        Parameters
        ----------
        question     : the user's current question (from st.chat_input)
        chat_history : previous messages from st.session_state, used for memory
        """
        if not self.qa_chain:
            raise ValueError("No document loaded. Call load_document() first.")

        history_text = self._format_history(chat_history or [])

        # Retrieve context chunks upfront so the clarification gate can
        # inspect the document before deciding if the question makes sense.
        retriever = self.vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": self.top_k},
        )
        context_docs = retriever.invoke(question)
        context_text = "\n\n".join([doc.page_content for doc in context_docs])

        # ── Clarification gate ────────────────────────────────────────────
        # Ask the LLM whether the question is interpretable given the context.
        # If not, return a clarifying question instead of a hallucinated answer.
        clarify_chain = CLARIFY_PROMPT | self.llm
        clarify_result = clarify_chain.invoke({
            "context": context_text,
            "input": question,
            "chat_history": history_text,
        })
        clarify_text = clarify_result.content.strip()

        if clarify_text.startswith("CLARIFY:"):
            # Extract the clarifying question and surface it to the user
            clarifying_question = clarify_text[len("CLARIFY:"):].strip()
            return {
                "answer": f"Could you clarify — {clarifying_question}",
                "source_pages": [],
                "needs_clarification": True,
            }

        # ── Full RAG chain ────────────────────────────────────────────────
        # Question passed clarification — run the retrieval + generation chain.
        # The chain internally retrieves chunks again and passes them to GPT
        # along with the question and formatted chat history.
        result = self.qa_chain.invoke({
            "input": question,
            "chat_history": history_text,
        })

        # Extract page numbers from chunk metadata (1-indexed for display).
        # FAISS returns metadata from the original LangChain Document objects,
        # which include the page number assigned by PyPDFLoader / Docx2txtLoader.
        source_pages = sorted(set([
            doc.metadata.get("page", 0) + 1
            for doc in result.get("context", [])
        ]))

        return {
            "answer": result["answer"],
            "source_pages": source_pages,
            "needs_clarification": False,
        }

    def save_index(self, path: str = "faiss_index") -> str:
        """
        Persist the FAISS vector index to disk.
        Useful if you want to reload a previously processed document without
        re-embedding it (saves API calls and processing time).

        Not currently called by app.py but available for future use.
        """
        if self.vectorstore:
            self.vectorstore.save_local(path)
        return path