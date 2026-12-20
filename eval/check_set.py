"""
check_set.py — validates the evaluation set BEFORE any run, then freezes it.

1. Every 'evidence' phrase must appear verbatim (after whitespace/quote
   normalisation) in its document. For the PDF, the pages containing it are
   recorded as the gold pages.
2. Every 'must' regex must compile.
3. Writes FROZEN.txt with the SHA-256 of eval_set.json, so any later edit to
   the questions or answer keys is detectable.

Usage:  python check_set.py [eval_set.json | eval_set_holdout.json]
"""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).parent


def norm(s: str) -> str:
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')
    s = s.replace("\u2013", "-").replace("\u2014", "-").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def load_pages(path: Path):
    """Return list of (page_number or None, text)."""
    if path.suffix == ".pdf":
        from pypdf import PdfReader
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(PdfReader(str(path)).pages)]
    import docx
    d = docx.Document(str(path))
    return [(None, "\n".join(p.text for p in d.paragraphs))]


def iter_items(data):
    for it in data["single"]:
        yield it["id"], it["doc"], it
    for ch in data["chains"]:
        for i, t in enumerate(ch["turns"], 1):
            yield f"{ch['id']}.{i}", ch["doc"], t


def paths(set_name):
    stem = Path(set_name).stem.replace("eval_set", "").lstrip("_")
    sfx = f"_{stem}" if stem else ""
    return HERE / set_name, HERE / f"gold_pages{sfx}.json", HERE / f"FROZEN{sfx}.txt"


def main():
    set_name = sys.argv[1] if len(sys.argv) > 1 else "eval_set.json"
    set_path, gold_path, frozen_path = paths(set_name)
    data = json.loads(set_path.read_text(encoding="utf-8"))
    pages = {k: load_pages(HERE / v) for k, v in data["documents"].items()}
    errors, gold = [], {}
    for item_id, doc, it in iter_items(data):
        for rx in it.get("must", []) + it.get("must_not", []) + ([it["partial_ok"]] if "partial_ok" in it else []):
            try:
                re.compile(rx, re.I)
            except re.error as e:
                errors.append(f"{item_id}: bad regex {rx!r}: {e}")
        ev = it.get("evidence")
        if ev:
            hits = [pg for pg, txt in pages[doc] if norm(ev) in norm(txt)]
            if not hits:
                errors.append(f"{item_id}: evidence not found in {doc}: {ev!r}")
            gold[item_id] = [h for h in hits if h is not None]
    n_single = len(data["single"])
    n_turns = sum(len(c["turns"]) for c in data["chains"])
    print(f"Items: {n_single} single questions + {len(data['chains'])} chains ({n_turns} turns) = {n_single + n_turns} turns")
    if errors:
        print("ERRORS:")
        for e in errors:
            print("  -", e)
        sys.exit(1)
    gold_path.write_text(json.dumps(gold, indent=1), encoding="utf-8")
    digest = hashlib.sha256(set_path.read_bytes()).hexdigest()
    frozen_path.write_text(
        f"{set_name} sha256 = {digest}\nFrozen before the first run. Any change to questions or keys changes this hash.\n",
        encoding="utf-8")
    print("All evidence phrases found; all regexes valid.")
    print(f"Frozen: sha256 {digest[:16]}…")


if __name__ == "__main__":
    main()
