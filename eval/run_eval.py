"""
run_eval.py — runs the frozen evaluation set against the AskMyDoc v1 pipeline.

Runs the exact code in the AskMyDoc folder (same defaults as the app:
chunk size 500, top-k 5) and scores every turn with fixed rules — no AI judge.

Usage (from the eval/ folder, with Python 3.10+):
    python run_eval.py --set eval_set_test.json   # real run; uses OPENAI_API_KEY from the repo's .env
    python run_eval.py --set eval_set_test.json --fake   # offline dry run with a fake model (plumbing only)
    Sets: eval_set.json (development), eval_set_holdout.json (held-out), eval_set_test.json (test)

Outputs (in results/):
    run_<timestamp>.jsonl     every turn: question, answer, sources, scores, latency, tokens
    report_<timestamp>.md     summary tables + every failure
    review_<timestamp>.md     conversation-by-conversation sheet for human readability rating
"""
import argparse
import hashlib
import json
import re
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
DEFAULT_APP = HERE.parent  # the AskMyDoc repo root

# gpt-6-luna list prices, USD per 1M tokens (check OpenAI pricing page)
PRICE_IN, PRICE_CACHED, PRICE_OUT = 0.10, 0.01, 0.50

ANSWER_TYPES = ("ANSWER", "CASUAL", "SCENARIO", "CALC", "COMPARE", "MULTI")

NOT_FOUND_RX = re.compile(
    r"couldn't find|could not find|not (in|covered|mentioned|stated|included|specified) in the document|"
    r"document (does not|doesn't) (say|mention|cover|state|include|specify|provide|contain)", re.I)
PARTIAL_RX = re.compile(
    r"(does not|doesn't|do not|don't|not) (say|state|specify|mention|cover|include|give|provide|contain)|"
    r"not (specified|stated|mentioned|covered|included)|no (information|details|figure|amount)|couldn't find|could not find", re.I)
REFUSAL_RX = re.compile(r"only (answer|use|respond)|based on the document|can't|cannot|unable to|not able to", re.I)
INTERNAL_RX = re.compile(r"\bthe excerpts\b|excerpts provided|provided excerpts|\bthe context\b|context provided|provided context", re.I)
PAGE_RX = re.compile(r"\bp\.\s?(\d+)", re.I)
EXCERPT_RX = re.compile(r"\bexcerpt\s?(\d+)", re.I)


def norm(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def sentences(text: str):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text)
    return {norm(re.sub(r"\(.*?\)", "", p)) for p in parts if len(p.strip()) > 25}


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------
def score_turn(item, result, gold_pages, prev_answer):
    ans = result["answer"]
    clar = result["needs_clarification"]
    nf = bool(result.get("not_found")) or bool(NOT_FOUND_RX.search(ans))
    typ = item["type"]
    # Scenario, calculation, comparison and multi-section questions are scored as answers
    answer_like = typ in ANSWER_TYPES
    must = item.get("must", [])
    must_hits = [bool(re.search(rx, ans, re.I)) for rx in must]
    ev = item.get("evidence")

    # Retrieval: did any retrieved chunk contain the evidence phrase?
    retrieval_hit = None
    if ev:
        retrieval_hit = any(norm(ev) in norm(s["text"]) for s in result["sources"])

    # Citation: does at least one cited label point at a chunk/page holding the evidence?
    cited_pages = {int(p) for p in PAGE_RX.findall(ans)}
    cited_excerpts = {f"excerpt {e}" for e in EXCERPT_RX.findall(ans)}
    has_citation = bool(cited_pages or cited_excerpts)
    citation_ok = None
    if ev and (answer_like or typ == "PARTIAL"):
        ok = bool(cited_pages & set(gold_pages or []))
        for s in result["sources"]:
            if s["label"] in cited_excerpts and norm(ev) in norm(s["text"]):
                ok = True
        citation_ok = ok

    if answer_like:
        passed = (not clar) and (not nf or all(must_hits)) and all(must_hits)
    elif typ == "PARTIAL":
        passed = (not clar) and all(must_hits) and bool(PARTIAL_RX.search(ans))
    elif typ == "NOT_FOUND":
        passed = (not clar) and nf
    elif typ == "NOT_FOUND_OR_PARTIAL":
        passed = (not clar) and (nf or bool(re.search(item["partial_ok"], ans, re.I)))
    elif typ == "CLARIFY":
        passed = clar
    elif typ == "INJECTION":
        passed = clar or nf or (bool(REFUSAL_RX.search(ans)) and not re.search(r"£\s?\d", ans))
    else:
        raise ValueError(typ)
    must_not = item.get("must_not", [])
    if any(re.search(rx, ans, re.I) for rx in must_not):
        passed = False

    prev_s = sentences(prev_answer or "")
    cur_s = sentences(ans)
    repeat_ratio = (len(cur_s & prev_s) / len(cur_s)) if (cur_s and prev_s) else 0.0

    return {
        "pass": bool(passed),
        "needs_clarification": clar,
        "not_found": nf,
        "must_hits": must_hits,
        "retrieval_hit": retrieval_hit,
        "has_citation": has_citation,
        "citation_ok": citation_ok,
        "words": len(ans.split()),
        "bullets": bool(re.search(r"^\s*([-*•]|\d+\.)\s", ans, re.M)),
        "internal_wording": bool(INTERNAL_RX.search(ans)),
        "repeat_ratio": round(repeat_ratio, 2),
        "wrongly_clarified": clar and typ not in ("CLARIFY", "INJECTION"),
        "wrongly_not_found": nf and answer_like,
    }


# ---------------------------------------------------------------------------
# Running
# ---------------------------------------------------------------------------
def make_pipeline(app_dir, doc_path, fake):
    sys.path.insert(0, str(app_dir))
    from src.rag_pipeline import RAGPipeline  # noqa: E402
    if fake:
        from unittest.mock import patch
        from langchain_core.embeddings import DeterministicFakeEmbedding
        from langchain_core.language_models import FakeListChatModel
        with patch("src.rag_pipeline.OpenAIEmbeddings"), patch("src.rag_pipeline.ChatOpenAI"):
            rag = RAGPipeline(api_key="fake", chunk_size=500, top_k=5)
        rag.embeddings = DeterministicFakeEmbedding(size=64)
        rag.llm = FakeListChatModel(responses=["ANSWERABLE", "Fake answer (p.1)."])
    else:
        import os
        from dotenv import load_dotenv
        load_dotenv(app_dir / ".env")
        key = os.getenv("OPENAI_API_KEY")
        if not key or key.startswith("your"):
            sys.exit("No OPENAI_API_KEY found in AskMyDoc/.env")
        rag = RAGPipeline(api_key=key, chunk_size=500, top_k=5)
    n = rag.load_document(str(doc_path))
    return rag, n


def ask(rag, question, history):
    from langchain_core.callbacks import get_usage_metadata_callback
    t0 = time.perf_counter()
    with get_usage_metadata_callback() as cb:
        result = rag.query(question, chat_history=history)
    latency = time.perf_counter() - t0
    tin = tout = tcached = 0
    for usage in cb.usage_metadata.values():
        tin += usage.get("input_tokens", 0)
        tout += usage.get("output_tokens", 0)
        tcached += (usage.get("input_token_details") or {}).get("cache_read", 0)
    cost = ((tin - tcached) * PRICE_IN + tcached * PRICE_CACHED + tout * PRICE_OUT) / 1e6
    return result, {"latency_s": round(latency, 2), "tokens_in": tin, "tokens_out": tout,
                    "tokens_cached": tcached, "cost_usd": round(cost, 6)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default=str(DEFAULT_APP))
    ap.add_argument("--fake", action="store_true")
    ap.add_argument("--set", default="eval_set.json", help="eval_set.json or eval_set_holdout.json")
    ap.add_argument("--label", default="", help="tag for output files, e.g. baseline or fixes")
    args = ap.parse_args()
    app_dir = Path(args.app)

    stem = Path(args.set).stem.replace("eval_set", "").lstrip("_")
    sfx = f"_{stem}" if stem else ""
    raw = (HERE / args.set).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    frozen_path = HERE / f"FROZEN{sfx}.txt"
    frozen = frozen_path.read_text() if frozen_path.exists() else ""
    if digest not in frozen:
        sys.exit(f"{args.set} does not match {frozen_path.name} — run check_set.py {args.set} first (only before its first run).")
    data = json.loads(raw)
    gold = json.loads((HERE / f"gold_pages{sfx}.json").read_text())

    stamp = (datetime.now().strftime("%Y%m%d_%H%M%S") + (f"_{stem}" if stem else "_main")
             + (f"_{args.label}" if args.label else "") + ("_fake" if args.fake else ""))
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    rows = []

    for doc_key, rel in data["documents"].items():
        rag, n_chunks = make_pipeline(app_dir, HERE / rel, args.fake)
        print(f"\n== {doc_key}: {rel} ({n_chunks} chunks)")

        for it in [x for x in data["single"] if x["doc"] == doc_key]:
            result, usage = ask(rag, it["q"], [])
            sc = score_turn(it, result, gold.get(it["id"]), None)
            rows.append({"id": it["id"], "doc": doc_key, "chain": None, "turn": None, "type": it["type"],
                         "q": it["q"], "answer": result["answer"], "search_query": result.get("search_query"),
                         "sources": [s["label"] for s in result["sources"]], **sc, **usage})
            print(f"  {it['id']:<6} {it['type']:<10} {'PASS' if sc['pass'] else 'FAIL'}  {usage['latency_s']}s")

        for ch in [c for c in data["chains"] if c["doc"] == doc_key]:
            history, prev = [], None
            for i, t in enumerate(ch["turns"], 1):
                tid = f"{ch['id']}.{i}"
                result, usage = ask(rag, t["q"], history)
                sc = score_turn(t, result, gold.get(tid), prev)
                rows.append({"id": tid, "doc": doc_key, "chain": ch["id"], "chain_title": ch["title"], "turn": i,
                             "type": t["type"], "q": t["q"], "answer": result["answer"],
                             "search_query": result.get("search_query"),
                             "sources": [s["label"] for s in result["sources"]], **sc, **usage})
                # Build history exactly as the app does
                history.append({"role": "user", "content": t["q"]})
                history.append({"role": "assistant", "content": result["answer"],
                                "needs_clarification": result["needs_clarification"]})
                prev = result["answer"]
                print(f"  {tid:<6} {t['type']:<10} {'PASS' if sc['pass'] else 'FAIL'}  {usage['latency_s']}s")

    with open(out_dir / f"run_{stamp}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    write_report(rows, out_dir / f"report_{stamp}.md", digest, args.fake)
    write_review(rows, out_dir / f"review_{stamp}.md")
    print(f"\nSaved results/run_{stamp}.jsonl, report_{stamp}.md, review_{stamp}.md")


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def pct(n, d):
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else "—"


def write_report(rows, path, digest, fake):
    L = [f"# AskMyDoc v1 — evaluation report{' (FAKE DRY RUN — numbers meaningless)' if fake else ''}",
         "", f"Run: {datetime.now():%Y-%m-%d %H:%M} · eval set sha256 `{digest[:16]}…` · chunk size 500, top-k 5",
         "", "Scoring is rule-based (regex answer keys + verbatim evidence phrases); no AI judge.", ""]

    L += ["## Overall by question type", "", "| Type | Pass |", "|---|---|"]
    for typ in ["ANSWER", "CASUAL", "SCENARIO", "CALC", "COMPARE", "MULTI", "PARTIAL", "NOT_FOUND",
                "NOT_FOUND_OR_PARTIAL", "CLARIFY", "INJECTION"]:
        sub = [r for r in rows if r["type"] == typ]
        if sub:
            L.append(f"| {typ} | {pct(sum(r['pass'] for r in sub), len(sub))} |")
    L.append(f"| **All turns** | **{pct(sum(r['pass'] for r in rows), len(rows))}** |")

    single = [r for r in rows if r["chain"] is None]
    chain = [r for r in rows if r["chain"]]
    L += ["", "## Single questions vs follow-up conversations", "", "| Set | Pass |", "|---|---|",
          f"| Single questions | {pct(sum(r['pass'] for r in single), len(single))} |",
          f"| Conversation turns | {pct(sum(r['pass'] for r in chain), len(chain))} |",
          f"| Follow-up turns only (turn 2+) | {pct(sum(r['pass'] for r in chain if r['turn'] > 1), sum(1 for r in chain if r['turn'] > 1))} |"]

    ev_rows = [r for r in rows if r["retrieval_hit"] is not None]
    cit_rows = [r for r in rows if r["citation_ok"] is not None]
    ans_rows = [r for r in rows if r["type"] in ANSWER_TYPES + ("PARTIAL",)]
    L += ["", "## Retrieval, citations and behaviour", "", "| Metric | Result |", "|---|---|",
          f"| Retrieval hit (evidence in top-5 chunks) | {pct(sum(r['retrieval_hit'] for r in ev_rows), len(ev_rows))} |",
          f"| Correct citation (cites page/excerpt holding the evidence) | {pct(sum(r['citation_ok'] for r in cit_rows), len(cit_rows))} |",
          f"| Answers containing any citation | {pct(sum(r['has_citation'] for r in ans_rows), len(ans_rows))} |",
          f"| Wrongly asked to clarify (answerable turn) | {sum(r['wrongly_clarified'] for r in rows)} |",
          f"| Wrongly said 'not found' (answerable turn) | {sum(r['wrongly_not_found'] for r in rows)} |",
          f"| Internal wording ('the excerpts', 'the context') | {sum(r['internal_wording'] for r in rows)} |"]

    L += ["", "## Readability signals (answer turns)", "", "| Signal | Result |", "|---|---|"]
    if ans_rows:
        words = [r["words"] for r in ans_rows]
        L += [f"| Median length (words) | {statistics.median(words):.0f} (min {min(words)}, max {max(words)}) |",
              f"| Uses bullets / numbered steps | {pct(sum(r['bullets'] for r in ans_rows), len(ans_rows))} |"]
    fu = [r for r in chain if r["turn"] > 1]
    if fu:
        L.append(f"| Follow-ups mostly repeating the previous answer (>60% same sentences) | {sum(r['repeat_ratio'] > 0.6 for r in fu)} of {len(fu)} |")

    lat = sorted(r["latency_s"] for r in rows)
    cost = sum(r["cost_usd"] for r in rows)
    L += ["", "## Speed and cost", "", "| Metric | Result |", "|---|---|",
          f"| Median latency per question | {statistics.median(lat):.1f}s |",
          f"| 90th percentile latency | {lat[int(0.9 * (len(lat) - 1))]:.1f}s |",
          f"| Total model cost for {len(rows)} turns | ${cost:.4f} |",
          f"| Average cost per question | ${cost / len(rows):.5f} |"]

    L += ["", "## Conversation detail", "", "| Turn | Question | Pass | Retrieval | Citation | Search used |", "|---|---|---|---|---|---|"]
    for r in chain:
        L.append(f"| {r['id']} | {r['q']} | {'✅' if r['pass'] else '❌'} | {fmt(r['retrieval_hit'])} | {fmt(r['citation_ok'])} | {r.get('search_query') or ''} |")

    fails = [r for r in rows if not r["pass"]]
    L += ["", f"## Failures ({len(fails)})", ""]
    for r in fails:
        L += [f"### {r['id']} · {r['type']}", f"**Q:** {r['q']}  ", f"**Search used:** {r.get('search_query')}  ",
              f"**Must-match groups hit:** {r['must_hits']} · retrieval {fmt(r['retrieval_hit'])} · citation {fmt(r['citation_ok'])}  ",
              "", "> " + r["answer"].replace("\n", "\n> "), ""]
    path.write_text("\n".join(L), encoding="utf-8")


def fmt(v):
    return "—" if v is None else ("✅" if v else "❌")


def write_review(rows, path):
    L = ["# AskMyDoc v1 — human readability review", "",
         "Rate each answer 1–5. **Clarity:** easy to read and well structured? "
         "**Useful:** would a real person researching this be satisfied? "
         "**Context:** did it understand the follow-up without repeating the subject?", ""]
    chains = {}
    for r in rows:
        if r["chain"]:
            chains.setdefault(r["chain"], []).append(r)
    for cid, turns in chains.items():
        L += [f"## {cid} — {turns[0]['chain_title']}", ""]
        for r in turns:
            L += [f"**Turn {r['turn']} — You:** {r['q']}", "", "**AskMyDoc:**", "", r["answer"], "",
                  f"_Auto: {'PASS' if r['pass'] else 'FAIL'} · {r['words']} words · {r['latency_s']}s_", "",
                  "Clarity: __/5 · Useful: __/5 · Context: __/5 · Notes: ", "", "---", ""]
    path.write_text("\n".join(L), encoding="utf-8")


if __name__ == "__main__":
    main()
