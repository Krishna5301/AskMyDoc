# AskMyDoc

> **Newer:** [AskMyDoc v2](https://github.com/Krishna5301/askmydoc-v2) — evaluated, permission-aware RAG over UK legislation and contracts, with every design choice measured on a 98-question test set.

![AskMyDoc asks a clarifying question when a request is vague, then answers with page citations](docs/clarify_and_cite.png)

*A vague request ("explain") gets a clarifying question; the answer cites the pages it came from.*

A RAG-powered (Retrieval-Augmented Generation) document assistant that lets you upload PDFs or Word documents and converse with them in plain English. Instead of hunting for keywords, you get precise, grounded answers drawn directly from the text—complete with page citations so you can verify the information yourself.

Built with **LangChain**, **OpenAI**, **FAISS**, and **Streamlit**.

---

## ✨ What makes it special?

*   **File Flexibility:** Seamlessly accepts both PDF and Word (.docx) documents.
*   **Smart Document Overview:** As soon as you process a document, the app automatically generates a structured, plain-English summary (covering purpose, author, topics, and key takeaways) so you know exactly what you're looking at.
*   **Clarification Gate:** If you ask a question that is entirely uninterpretable, the app won't hallucinate an answer. Instead, it uses a separate, lightweight prompt to check the question's validity and will ask you for clarification if needed.
*   **Context-Aware Memory:** The app remembers your conversation history in the session state, allowing you to ask natural follow-up questions using pronouns like "it" or "they".
*   **Sourced Answers:** Responses include inline source tags identifying the exact page numbers the information was pulled from.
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
Clarification Gate               <-- Checks if the question actually makes sense
    |
    v
GPT-3.5-Turbo (temp=0)           <-- Formats a deterministic, factual answer
    |
    v
Answer + Page Citations --> UI
```

### 🧠 Design Decisions

| Decision | The "Why" |
|:--- |:--- |
| **Recursive Text Splitting** | Splits at natural boundaries (paragraphs, then sentences, then words) to avoid awkward mid-sentence cuts. |
| **15% Chunk Overlap** | Ensures sentences right at the edge of a chunk aren't lost, giving the AI complete context. |
| **text-embedding-3-small** | Offers the best balance of speed, low cost, and accuracy for document retrieval. |
| **Temperature = 0** | Keeps the LLM focused and deterministic, heavily minimizing the chance of hallucinations. |
| **In-Memory FAISS** | Requires zero infrastructure or database setup, making it perfect for documents up to ~500 pages. |

---

##  Getting Started

### 1. Clone the repository
```bash
git clone https://github.com/Krishna5301/AskMyDoc.git
cd AskMyDoc
```

### 2. Create a virtual environment
```bash
python -m venv venv
source venv/bin/activate       # On Windows: venv\Scripts\activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Set your API Key
The app requires an OpenAI API key to run.

*   **Option A (Recommended):** Copy `.env.example` to `.env` and paste your key inside.
*   **Option B:** Edit `app.py` directly and replace `os.getenv("OPENAI_API_KEY")` with your actual key string.

### 5. Run the app
```bash
streamlit run app.py
```
Open your browser to [http://localhost:8501](http://localhost:8501). Upload a file in the sidebar, click **Process document**, and start chatting!

---

## Tuning Guidance

You can tweak how the AI reads your document using the sidebar sliders:

*   **Dense technical documents:** Try a lower chunk size (250–350) and a higher top-k (6–8) to grab highly specific facts.
*   **Long narrative documents:** Try a higher chunk size (600–800) and a lower top-k (3–4) to capture broader themes.

---

## Cost Expectation

AI shouldn't break the bank. Here is an estimated breakdown for a typical 50-page document:

| Operation | Approximate Cost |
|:--- |:--- |
| Embedding the entire document | ~$0.001 |
| Asking one question | ~$0.001 |
| Asking 100 questions | ~$0.10 |

A standard $5 API credit will easily get you through months of personal use and testing.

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
