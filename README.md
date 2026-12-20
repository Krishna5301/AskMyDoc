# AskMyDoc

**▶ Live demo: [askmydoc-krishna.streamlit.app](https://askmydoc-krishna.streamlit.app/)** — upload a PDF or Word file, or click **Or try a sample document** to test it in one click.

> **Newer:** [AskMyDoc v2](https://github.com/Krishna5301/askmydoc-v2) — evaluated, permission-aware RAG over UK legislation and contracts, with every design choice measured on a 98-question evaluation set.

![AskMyDoc asks a clarifying question when a request is vague, then answers with page citations](docs/clarify_and_cite.png)

*A vague request ("explain") gets a clarifying question; the answer cites the pages it came from.*

A RAG-powered (Retrieval-Augmented Generation) document assistant that lets you upload PDFs or Word documents and converse with them in plain English. Instead of hunting for keywords, you get precise, grounded answers drawn directly from the text—complete with page citations so you can verify the information yourself.

Built with **LangChain**, **OpenAI**, **FAISS**, and **Streamlit**.

---

## ✨ What makes it special?

*   **File Flexibility:** Seamlessly accepts both PDF and Word (.docx) documents.
*   **Smart Document Overview:** As soon as you process a document, the app automatically generates a structured, plain-English summary (covering purpose, author, topics, and key takeaways) so you know exactly what you're looking at.
*   **Grounded Answers:** The model answers only from the retrieved parts of your document. If the answer isn't there, it says *"I couldn't find this in the document."* instead of guessing.
*   **Per-Point Citations:** Each point in an answer cites where it came from — `(p.12)` for PDFs, `(excerpt 3)` for Word files, which have no page numbers. A **Show retrieved excerpts** panel under every answer shows the exact text used, so any claim can be checked.
*   **Clarification Gate:** If a request is too vague to answer (e.g. a bare "explain" with nothing to refer back to), the app asks you to clarify instead of guessing.
*   **Follow-up Rewriting:** In the same check, follow-ups like "explain" or "tell me more about that" are rewritten into a self-contained search using the conversation, so retrieval looks for the real subject — with no extra model call.
*   **Context-Aware Memory:** Recent conversation turns are passed to the model so follow-ups using "it" or "they" make sense (capped to keep cost bounded).
*   **Evaluation Suite:** Optional RAGAS-style scoring (faithfulness, answer relevancy, context precision and recall) on each answer or on an auto-generated test set. Because the test questions and the judge are both model-generated, treat these scores as a quick health signal rather than a benchmark.
*   **Dynamic Tuning:** A sidebar lets you adjust retrieval settings on the fly, such as chunk size (200–800 characters) and the number of chunks retrieved per query (1–10).

---

## 🏗️ How it works (Under the Hood)

Here is the journey your document takes from upload to answer:

```text
PDF / DOCX
    |
    v
PyPDFLoader / Docx2txtLoader
    |
    v
RecursiveCharacterTextSplitter   <-- Splits text with 15% overlap to keep context intact
    |
    v
OpenAI (text-embedding-3-small)  <-- Turns text chunks into searchable vectors
    |
    v
FAISS Vector Store               <-- Stores vectors in an in-memory similarity index
    |
    |  <-- You ask a question!
    v
Top-K Similarity Search          <-- Finds the chunks most relevant to your query
    |
    v
Clarification Gate               <-- Asks back if the request is too vague;
    |                                otherwise rewrites follow-ups into a standalone
    |                                search (re-searching if the query changed)
    v
gpt-6-luna (low reasoning)       <-- Answers only from the labelled chunks,
    |                                citing a label after each point
    v
Answer + Citations + Retrieved Excerpts --> UI
```

Each question costs two model calls (gate + answer). The model is set by `OPENAI_MODEL` (default `gpt-6-luna`) and `OPENAI_REASONING_EFFORT` (default `low`), so it can be changed without code edits when OpenAI retires a model.

### 🧠 Design Decisions

| Decision | The "Why" |
|:--- |:--- |
| **Recursive Text Splitting** | Splits at natural boundaries (paragraphs, then sentences, then words) to avoid awkward mid-sentence cuts. |
| **15% Chunk Overlap** | Ensures sentences right at the edge of a chunk aren't lost, giving the AI complete context. |
| **text-embedding-3-small** | Offers the best balance of speed, low cost, and accuracy for document retrieval. |
| **Grounding prompt + labelled chunks** | Each retrieved chunk is labelled with its page (or excerpt number) and the model must cite those labels or say the answer isn't in the document. This makes answers checkable instead of relying on the model to be careful. |
| **One retrieval per question** | The clarification gate and the answer share the same search results; a second search happens only when a follow-up was rewritten. |
| **In-Memory FAISS** | Requires zero infrastructure or database setup, which suits single-document sessions. |
| **Demo limits** | The hosted demo runs on my API key, so it caps uploads at 10 MB and each session at 5 documents and 20 questions. |

---

## 📏 Evaluation

Tested on question sets over three public GOV.UK guides, including one document used only for the final test. Answer keys are tied to verbatim quotes from the documents, the test set was frozen before its first run, and scoring is rule-based (no AI judge).

| Independent test set (74 turns) | Result |
|:--- |:--- |
| All turns, as scored | **69/74 (93%)** |
| Follow-up turns in multi-turn conversations | 26/27 |
| Calculations applying the document's rules to new numbers | 7/7 |
| Correct page/excerpt cited | 61/63 |

Two of the five failures are marking errors; the three real ones (two retrieval misses, one multi-rule reasoning slip) are documented. Method, limitations and every answer: [`eval/`](eval/README.md).

---

##  Getting Started

### 1. Clone the repository
```bash
git clone https://github.com/Krishna5301/AskMyDoc.git
cd AskMyDoc
```

### 2. Create a virtual environment (Python 3.10+; 3.12 recommended)
```bash
python3.12 -m venv venv
source venv/bin/activate       # On Windows: venv\Scripts\activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Set your API Key
The app requires an OpenAI API key to run.

*   **Locally:** copy `.env.example` to `.env` and paste your key inside (`.env` is git-ignored).
*   **Streamlit Community Cloud:** add `OPENAI_API_KEY = "..."` in the app's **Secrets** settings.

Never hard-code the key in the source.

### 5. Run the app
```bash
streamlit run app.py
```
Open your browser to [http://localhost:8501](http://localhost:8501). Upload a file in the sidebar and click **Process document**, or click **Or try a sample document**.

### 6. Run the tests
```bash
pip install pytest
pytest tests/ -v
```
The tests use a fake model and fake embeddings, so they run offline with no API key or cost.

### Sample document
`samples/uk_holiday_entitlement_guide.pdf` is built from the GOV.UK [Holiday entitlement](https://www.gov.uk/holiday-entitlement-rights) guide and contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).

---

## Tuning Guidance

You can tweak how the AI reads your document using the sidebar sliders:

*   **Dense technical documents:** Try a lower chunk size (250–350) and a higher top-k (6–8) to grab highly specific facts.
*   **Long narrative documents:** Try a higher chunk size (600–800) and a lower top-k (3–4) to capture broader themes.

---

## Cost Expectation

Rough estimates for a typical 50-page document, based on OpenAI's published per-token prices (check current pricing):

| Operation | Approximate Cost |
|:--- |:--- |
| Embedding the entire document | ~$0.001 |
| Asking one question (2 model calls) | under $0.001 |
| Live evaluation scoring (optional) | several extra calls per question |

A few dollars of API credit covers a lot of personal use and testing.

---

## What's Next?

Future updates planned for the project:
*   Support for indexing and querying multiple documents simultaneously.
*   A local LLM option (e.g., via Ollama) for completely free, offline, and private chats.
*   Persistent FAISS indexing so you don't have to re-process the same document on a fresh run.
*   Hybrid search capabilities combining traditional BM25 keyword matching with dense vector embeddings.
*   Streaming responses for a faster, ChatGPT-like feel.
*   Exportable chat logs (Text/PDF) to save your research.
*   A Dockerfile for simple, one-command deployment.

---

##  Author

**Krishna Chaitanya Goud Makthala**
*MSc Data Science, University of the West of England, Bristol*

- LinkedIn: linkedin.com/in/krishnachaitanyagoudmakthala
- GitHub: github.com/Krishna5301
- Email: krishnachaitanyagoudmakthala@gmail.com
