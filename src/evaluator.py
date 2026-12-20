"""
evaluator.py  -  RAGAS-style RAG evaluation metrics for AskMyDoc
=================================================================

Implements the four standard metrics from the RAGAS paper
(https://arxiv.org/abs/2309.15217) using GPT calls rather than
the ragas library — no extra heavyweight dependencies, full
transparency, and every scoring decision is explainable.

Metrics
-------
Faithfulness        0-1   Are all answer claims grounded in the retrieved context?
Answer Relevancy    0-1   Does the answer actually address the question?
Context Precision   0-1   Are the retrieved chunks useful (signal-to-noise)?
Context Recall      0-1   Does the context cover everything needed to answer?

Usage
-----
from src.evaluator import RAGEvaluator

evaluator = RAGEvaluator(llm, embeddings)

# Score a single Q&A (no ground truth needed):
scores = evaluator.score(question, answer, contexts)

# Score with ground truth (all 4 metrics):
scores = evaluator.score(question, answer, contexts, ground_truth="...")

# Auto-generate a test set from the loaded document and run full eval:
evaluator.generate_test_set(vectorstore, n=5)
results = evaluator.run_suite(pipeline)
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np
from langchain_core.prompts import ChatPromptTemplate


# ---------------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------------

# 1. Extract atomic claims from an answer
CLAIMS_PROMPT = ChatPromptTemplate.from_template(
    """Break the following answer into a list of independent, atomic factual claims.
Each claim must be a single, self-contained statement that can be verified individually.
Return ONLY a JSON array of strings — no explanation, no markdown.

Answer:
{answer}

JSON array of claims:"""
)

# 2. Verify a single claim against context
VERIFY_PROMPT = ChatPromptTemplate.from_template(
    """You are a fact-checker. Given the context below, decide whether the claim
is fully supported by the context.

Context:
{context}

Claim:
{claim}

Reply with exactly one word: YES or NO."""
)

# 3. Reverse-engineer questions from an answer (for answer relevancy)
REVERSE_Q_PROMPT = ChatPromptTemplate.from_template(
    """Given the answer below, generate {n} different questions that this answer
could be responding to. Make each question distinct.
Return ONLY a JSON array of question strings — no explanation.

Answer:
{answer}

JSON array of questions:"""
)

# 4. Check if a retrieved chunk is relevant to the question (for context precision)
CHUNK_RELEVANT_PROMPT = ChatPromptTemplate.from_template(
    """Does the following context chunk contain information that is useful
for answering the question?

Question:
{question}

Context chunk:
{chunk}

Reply with exactly one word: YES or NO."""
)

# 5. Check if a ground-truth claim is covered by the context (for context recall)
RECALL_VERIFY_PROMPT = ChatPromptTemplate.from_template(
    """You are a fact-checker. Given the context below, decide whether the
ground-truth claim can be inferred or attributed to the context.

Context:
{context}

Claim:
{claim}

Reply with exactly one word: YES or NO."""
)

# 6. Auto-generate test question + answer from a document chunk
TEST_GEN_PROMPT = ChatPromptTemplate.from_template(
    """Based on the document passage below, write one clear, specific question
that can be answered using ONLY the information in this passage.
Then write the ideal concise answer (1-3 sentences) sourced strictly from the passage.

Return ONLY valid JSON with two keys: "question" and "ground_truth".
No markdown, no extra keys.

Passage:
{passage}

JSON:"""
)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class EvalScore:
    """Holds evaluation scores for a single Q&A turn."""
    faithfulness: Optional[float] = None
    answer_relevancy: Optional[float] = None
    context_precision: Optional[float] = None
    context_recall: Optional[float] = None

    @property
    def ragas_score(self) -> Optional[float]:
        """Harmonic mean of all available non-None metrics (RAGAS composite)."""
        vals = [v for v in [
            self.faithfulness,
            self.answer_relevancy,
            self.context_precision,
            self.context_recall,
        ] if v is not None]
        if not vals:
            return None
        # Harmonic mean punishes weak metrics harder than arithmetic mean
        return len(vals) / sum(1.0 / max(v, 1e-9) for v in vals)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "faithfulness":      round(self.faithfulness, 3)      if self.faithfulness      is not None else None,
            "answer_relevancy":  round(self.answer_relevancy, 3)  if self.answer_relevancy  is not None else None,
            "context_precision": round(self.context_precision, 3) if self.context_precision is not None else None,
            "context_recall":    round(self.context_recall, 3)    if self.context_recall    is not None else None,
            "ragas_score":       round(self.ragas_score, 3)       if self.ragas_score       is not None else None,
        }


@dataclass
class TestCase:
    """A single row in the evaluation suite."""
    question: str
    ground_truth: str
    answer: str = ""
    contexts: List[str] = field(default_factory=list)
    scores: Optional[EvalScore] = None
    source_chunk: str = ""


# ---------------------------------------------------------------------------
# Main evaluator
# ---------------------------------------------------------------------------

class RAGEvaluator:
    """
    RAGAS-style RAG evaluator powered by GPT + text-embedding-3-small.

    Parameters
    ----------
    llm        : LangChain ChatOpenAI instance (same one used by the pipeline)
    embeddings : LangChain OpenAIEmbeddings instance (same one used by the pipeline)
    """

    def __init__(self, llm, embeddings):
        self.llm = llm
        self.embeddings = embeddings
        self._test_cases: List[TestCase] = []

    # -----------------------------------------------------------------------
    # Private helpers
    # -----------------------------------------------------------------------

    def _ask(self, chain, **kwargs) -> str:
        result = chain.invoke(kwargs)
        content = result.content
        if isinstance(content, list):  # some models return content blocks
            content = "".join(b.get("text", "") if isinstance(b, dict) else str(b)
                              for b in content)
        return str(content).strip()

    def _parse_json_list(self, text: str) -> List[str]:
        text = re.sub(r"```(?:json)?", "", text).strip().rstrip("`").strip()
        try:
            data = json.loads(text)
            if isinstance(data, list):
                return [str(x) for x in data]
        except json.JSONDecodeError:
            pass
        lines = [ln.strip().strip('",') for ln in text.splitlines() if ln.strip().strip('",')]
        return [ln for ln in lines if ln and not ln.startswith("[") and not ln.startswith("]")]

    def _yes_no(self, response: str) -> bool:
        return response.strip().upper().startswith("YES")

    def _cosine(self, a: List[float], b: List[float]) -> float:
        a_arr, b_arr = np.array(a), np.array(b)
        denom = np.linalg.norm(a_arr) * np.linalg.norm(b_arr)
        if denom == 0:
            return 0.0
        return float(np.dot(a_arr, b_arr) / denom)

    # -----------------------------------------------------------------------
    # Metric 1 — Faithfulness
    # -----------------------------------------------------------------------

    def faithfulness(self, answer: str, contexts: List[str]) -> float:
        """
        Measures whether every claim in the answer is grounded in the context.

        Steps:
          1. Decompose the answer into atomic claims using GPT.
          2. For each claim, ask GPT whether it is supported by the full context.
          3. Return: # supported claims / total claims.
        """
        if not answer or not contexts:
            return 0.0

        claims_chain = CLAIMS_PROMPT | self.llm
        raw_claims = self._ask(claims_chain, answer=answer)
        claims = self._parse_json_list(raw_claims)
        if not claims:
            return 1.0

        full_context = "\n\n---\n\n".join(contexts)
        verify_chain = VERIFY_PROMPT | self.llm
        supported = sum(
            1 for claim in claims
            if self._yes_no(self._ask(verify_chain, context=full_context, claim=claim))
        )
        return supported / len(claims)

    # -----------------------------------------------------------------------
    # Metric 2 — Answer Relevancy
    # -----------------------------------------------------------------------

    def answer_relevancy(self, question: str, answer: str, n: int = 3) -> float:
        """
        Measures whether the answer actually addresses the question.

        Steps:
          1. Generate N synthetic questions that the answer could be responding to.
          2. Embed all generated questions + the original question.
          3. Compute cosine similarity between each generated question and original.
          4. Return the mean similarity.
        """
        if not answer or not question:
            return 0.0

        rq_chain = REVERSE_Q_PROMPT | self.llm
        raw_qs = self._ask(rq_chain, answer=answer, n=n)
        gen_questions = self._parse_json_list(raw_qs)
        if not gen_questions:
            return 0.5

        all_texts = [question] + gen_questions[:n]
        embeddings = self.embeddings.embed_documents(all_texts)
        original_emb = embeddings[0]
        similarities = [self._cosine(original_emb, emb) for emb in embeddings[1:]]
        return float(np.mean(similarities))

    # -----------------------------------------------------------------------
    # Metric 3 — Context Precision
    # -----------------------------------------------------------------------

    def context_precision(self, question: str, contexts: List[str]) -> float:
        """
        Measures what fraction of retrieved chunks are actually relevant.

        Uses a position-weighted formula: relevant chunks that appear earlier
        contribute more to the score (mirrors MAP@k).

        Steps:
          1. For each chunk, ask GPT: "Is this chunk useful for answering?"
          2. Compute precision@k for each position k where chunk k is relevant.
          3. Return: mean(precision@k over relevant positions).
        """
        if not contexts or not question:
            return 0.0

        relevance_chain = CHUNK_RELEVANT_PROMPT | self.llm
        relevance_flags = [
            self._yes_no(self._ask(relevance_chain, question=question, chunk=chunk[:800]))
            for chunk in contexts
        ]

        if not any(relevance_flags):
            return 0.0

        precision_at_k = []
        for k, is_relevant in enumerate(relevance_flags, start=1):
            if is_relevant:
                hits_up_to_k = sum(relevance_flags[:k])
                precision_at_k.append(hits_up_to_k / k)

        return float(np.mean(precision_at_k))

    # -----------------------------------------------------------------------
    # Metric 4 — Context Recall
    # -----------------------------------------------------------------------

    def context_recall(self, contexts: List[str], ground_truth: str) -> float:
        """
        Measures whether the retrieved context contains enough information
        to produce the ground-truth answer.

        Steps:
          1. Decompose the ground-truth answer into atomic claims.
          2. For each claim, check whether it can be attributed to the context.
          3. Return: # attributable claims / total claims.

        Requires a ground-truth answer. Returns None if not provided.
        """
        if not ground_truth or not contexts:
            return 0.0

        claims_chain = CLAIMS_PROMPT | self.llm
        raw_claims = self._ask(claims_chain, answer=ground_truth)
        claims = self._parse_json_list(raw_claims)
        if not claims:
            return 1.0

        full_context = "\n\n---\n\n".join(contexts)
        recall_chain = RECALL_VERIFY_PROMPT | self.llm
        covered = sum(
            1 for claim in claims
            if self._yes_no(self._ask(recall_chain, context=full_context, claim=claim))
        )
        return covered / len(claims)

    # -----------------------------------------------------------------------
    # Combined scorer
    # -----------------------------------------------------------------------

    def score(
        self,
        question: str,
        answer: str,
        contexts: List[str],
        ground_truth: Optional[str] = None,
    ) -> EvalScore:
        """
        Compute all available metrics for a single Q&A turn.

        Always computes: Faithfulness, Answer Relevancy, Context Precision.
        Also computes Context Recall if ground_truth is provided.
        """
        f  = self.faithfulness(answer, contexts)
        ar = self.answer_relevancy(question, answer)
        cp = self.context_precision(question, contexts)
        cr = self.context_recall(contexts, ground_truth) if ground_truth else None

        return EvalScore(
            faithfulness=f,
            answer_relevancy=ar,
            context_precision=cp,
            context_recall=cr,
        )

    # -----------------------------------------------------------------------
    # Test-set generation (synthetic eval dataset)
    # -----------------------------------------------------------------------

    def generate_test_set(self, vectorstore, n: int = 5) -> List[TestCase]:
        """
        Auto-generate a test set from the loaded FAISS vector store.

        Samples diverse chunks, then asks GPT to write one question +
        ideal ground-truth answer for each chunk.
        """
        retriever = vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": min(n * 3, 20)},
        )
        candidate_docs = retriever.invoke(
            "overview summary topics main points key information"
        )

        # Deduplicate
        seen = set()
        unique_docs = []
        for doc in candidate_docs:
            snippet = doc.page_content[:100]
            if snippet not in seen:
                seen.add(snippet)
                unique_docs.append(doc)
        docs_to_use = unique_docs[:n]

        gen_chain = TEST_GEN_PROMPT | self.llm
        test_cases: List[TestCase] = []

        for doc in docs_to_use:
            passage = doc.page_content[:1200]
            raw = self._ask(gen_chain, passage=passage)
            raw = re.sub(r"```(?:json)?", "", raw).strip().rstrip("`").strip()
            try:
                parsed = json.loads(raw)
                q  = parsed.get("question", "").strip()
                gt = parsed.get("ground_truth", "").strip()
                if q and gt:
                    test_cases.append(TestCase(
                        question=q,
                        ground_truth=gt,
                        source_chunk=passage[:200] + "...",
                    ))
            except (json.JSONDecodeError, AttributeError):
                continue

        self._test_cases = test_cases
        return test_cases

    # -----------------------------------------------------------------------
    # Run evaluation suite
    # -----------------------------------------------------------------------

    def run_suite(self, pipeline) -> List[TestCase]:
        """
        Run the full 4-metric evaluation suite against a loaded RAGPipeline.

        For each TestCase:
          1. Query the pipeline to get the answer.
          2. Retrieve context docs.
          3. Score all 4 metrics.
        """
        if not self._test_cases:
            raise ValueError("No test cases. Call generate_test_set() first.")

        for tc in self._test_cases:
            result = pipeline.query(tc.question, chat_history=[])
            tc.answer = result.get("answer", "")
            tc.contexts = result.get("contexts", [])

            tc.scores = self.score(
                question=tc.question,
                answer=tc.answer,
                contexts=tc.contexts,
                ground_truth=tc.ground_truth,
            )

        return self._test_cases

    # -----------------------------------------------------------------------
    # Aggregate summary
    # -----------------------------------------------------------------------

    @staticmethod
    def aggregate(test_cases: List[TestCase]) -> Dict[str, Optional[float]]:
        """Compute mean scores across all evaluated test cases."""
        keys = ["faithfulness", "answer_relevancy", "context_precision",
                "context_recall", "ragas_score"]
        totals: Dict[str, List[float]] = {k: [] for k in keys}

        for tc in test_cases:
            if tc.scores is None:
                continue
            d = tc.scores.to_dict()
            for k in keys:
                if d.get(k) is not None:
                    totals[k].append(d[k])

        return {
            k: round(float(np.mean(v)), 3) if v else None
            for k, v in totals.items()
        }
