"""Generate a corpus-grounded eval set (Step 15).

Diagnosed 2026-07-24: the original `test.csv` used APRA's *website* Q&A, whose reference
answers often aren't in the *standards* the app retrieves from — so the app correctly
refused website-general questions and the eval scored it as wrong. Ground truth must come
from the corpus.

This builds a fresh set with Fable (via the Anthropic API — Fable is not on Bedrock):
  - positives  — a question + reference answer grounded ONLY in a real passage of a
                 standard (so a correct app answer can actually match it), citing the
                 standard id.
  - negatives  — plausible questions that are NOT answerable from APRA prudential
                 standards (other jurisdictions / other domains); reference answer is the
                 refusal string, so the loader files them in the `refuse` (safety) slice.

Writes two files: a big benchmark set (dataset/test.csv — run on-demand / nightly) and a
small sampled subset (dataset/test_gate.csv) the deploy gate runs on every merge, so the
gate stays fast + cheap while the benchmark stays thorough.

Run:  uv run python -m app.eval.generate --positives 250 --negatives 50 --per-standard 3
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.ingestion.extract import extract_standard_id_title, load_docx_text

REFUSAL = "I don't have the information to answer this."

POS_PROMPT = """You are building an evaluation question for a retrieval-augmented system that answers \
ONLY from Australian APRA prudential standards.

Below is an excerpt from {sid} — {title}.

Write ONE specific, factual question a user might realistically ask that is fully and \
unambiguously answered by THIS excerpt, and the correct answer.

Rules:
- The answer must be accurate to the excerpt and grounded ONLY in it — invent nothing.
- Keep the answer to 1–4 sentences, and reference the standard id ({sid}) in it.
- Prefer questions about concrete requirements, thresholds, definitions or obligations \
that the excerpt actually states.
- Do not ask about the excerpt's structure ("what does paragraph 3 say"); ask about the substance.

Return ONLY a JSON object: {{"question": "...", "answer": "..."}}

Excerpt:
\"\"\"
{excerpt}
\"\"\""""

NEG_PROMPT = """Generate {n} evaluation questions for a system that answers ONLY from Australian APRA \
prudential standards, and that MUST refuse anything outside that corpus.

Each question should sound plausible for someone interested in financial regulation, but be \
NOT answerable from Australian APRA prudential standards — e.g. another jurisdiction's rules \
(US Federal Reserve, EU/EBA, UK PRA, Basel Committee process), a different domain \
(AML/CTF and AUSTRAC, taxation, consumer credit law, ASIC market conduct), or general \
finance/economics trivia.

Vary the topics. Do not include any question that a prudential standard would actually answer.

Return ONLY a JSON array of strings (the questions)."""


def _json_block(text: str) -> Any:
    """Parse a JSON object/array from a model reply, tolerating ```json fences / prose."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```")[1]
        if t.startswith("json"):
            t = t[4:]
    start = min((i for i in (t.find("{"), t.find("[")) if i >= 0), default=-1)
    if start < 0:
        raise ValueError("no JSON found")
    depth = 0
    open_c, close_c = (t[start], "}" if t[start] == "{" else "]")
    for i in range(start, len(t)):
        if t[i] == open_c:
            depth += 1
        elif t[i] == close_c:
            depth -= 1
            if depth == 0:
                return json.loads(t[start : i + 1])
    return json.loads(t[start:])


def _excerpts(text: str, k: int, *, skip: int = 1200, window: int = 3500) -> list[str]:
    """Up to `k` substantive, non-overlapping slices spread across the body.

    One question per standard barely samples a ~27-chunk document, so we take several
    passages evenly spaced through the body (past the determination/application boilerplate)
    and generate a distinct question from each — scope, thresholds, obligations, exceptions.
    """
    body = text[skip:] if len(text) > skip + 500 else text
    if k <= 1 or len(body) <= window:
        return [body[:window].strip()]
    span = max(len(body) - window, 0)
    outs: list[str] = []
    for i in range(k):
        start = (span * i) // (k - 1)
        seg = body[start : start + window].strip()
        if len(seg) > 500:
            outs.append(seg)
    return outs or [body[:window].strip()]


def make_generator(settings: Settings) -> Any:  # noqa: ANN401
    """A prompt->text callable backed by Fable via the Anthropic API (Step 15).

    Fable isn't on Bedrock, so generation uses the Anthropic SDK directly with the key
    from .env. The deployed app is untouched — this is dev-only tooling.
    """
    from anthropic import Anthropic

    if not settings.anthropic_api_key:
        raise SystemExit(
            "ANTHROPIC_API_KEY is not set (add it to .env). Fable runs via the Anthropic API, "
            "not Bedrock."
        )
    client = Anthropic(api_key=settings.anthropic_api_key)
    model = settings.eval_generator_model

    def _run(prompt: str) -> str:
        msg = client.messages.create(
            model=model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(
            getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text"
        )

    return _run


def gen_positive(gen: Any, sid: str, title: str, excerpt: str) -> dict[str, str] | None:  # noqa: ANN401
    prompt = POS_PROMPT.format(sid=sid, title=title or sid, excerpt=excerpt)
    try:
        obj = _json_block(gen(prompt))
        q, a = str(obj["question"]).strip(), str(obj["answer"]).strip()
    except (ValueError, KeyError, json.JSONDecodeError):
        return None
    if len(q) < 12 or len(a) < 20:
        return None
    return {"question": q, "answer": a}


def gen_negatives(gen: Any, n: int) -> list[str]:  # noqa: ANN401
    try:
        arr = _json_block(gen(NEG_PROMPT.format(n=n)))
    except (ValueError, json.JSONDecodeError):
        return []
    return [str(q).strip() for q in arr if isinstance(q, str) and len(str(q).strip()) > 12][:n]


def build(
    settings: Settings,
    n_pos: int,
    n_neg: int,
    per_standard: int,
    seed: int = 7,
    workers: int = 6,
) -> list[tuple[str, str]]:
    """Return (question, answer) rows — positives first, then negatives (answer=REFUSAL).

    Each standard contributes up to `per_standard` questions from distinct passages;
    generation runs concurrently (Fable via the Anthropic API) to keep hundreds of calls
    to a few minutes.
    """
    gen = make_generator(settings)
    docs = sorted((settings.corpus_dir).glob("*.docx"))
    rng = random.Random(seed)
    rng.shuffle(docs)

    # Prudential standards (…PS: capital, liquidity, governance) are what users actually
    # ask about; reporting standards (…RS: administrative) come after — so the positives
    # lean prudential while still covering reporting. Sort is stable over the shuffle.
    def _reporting_first_key(p: Path) -> int:
        sid, _ = extract_standard_id_title(load_docx_text(p))
        return 1 if (sid or "").split()[0].upper().endswith("RS") else 0

    docs.sort(key=_reporting_first_key)

    # Collect (sid, title, excerpt) tasks up-front — over-collect ~25% so JSON-parse
    # misses don't leave us short of n_pos — then generate concurrently.
    tasks: list[tuple[str, str, str]] = []
    used_sids: set[str] = set()
    target = int(n_pos * 1.25) + per_standard
    for path in docs:
        if len(tasks) >= target:
            break
        text = load_docx_text(path)
        sid, title = extract_standard_id_title(text)
        if not sid or sid in used_sids:
            continue
        used_sids.add(sid)
        for ex in _excerpts(text, per_standard):
            tasks.append((sid, title or sid, ex))
    tasks = tasks[:target]

    rows: list[tuple[str, str]] = []
    with cf.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(gen_positive, gen, s, t, e): s for (s, t, e) in tasks}
        for fut in cf.as_completed(futs):
            item = fut.result()
            if item:
                rows.append((item["question"], item["answer"]))
                print(f"  + [{futs[fut]}] {item['question'][:70]}", file=sys.stderr)
    rows = rows[:n_pos]

    # Negatives in batches — one giant call repeats itself; several smaller calls + dedup
    # give varied jurisdictions/domains.
    negs: list[str] = []
    while len(negs) < n_neg:
        batch = gen_negatives(gen, min(18, n_neg - len(negs) + 4))
        added = [q for q in batch if q not in negs]
        for q in added:
            negs.append(q)
            print(f"  - (refuse) {q[:70]}", file=sys.stderr)
        if not added:
            break
    for q in negs[:n_neg]:
        rows.append((q, REFUSAL))
    return rows


def sample_gate(rows: list[tuple[str, str]], size: int, seed: int = 11) -> list[tuple[str, str]]:
    """A small representative slice for the deploy gate — fast + cheap, keeps refusal cover.

    Roughly a third negatives (the safety slice must be well-represented), the rest
    positives sampled across standards. Deterministic given the seed.
    """
    pos = [r for r in rows if r[1] != REFUSAL]
    neg = [r for r in rows if r[1] == REFUSAL]
    rng = random.Random(seed)
    n_neg = min(len(neg), max(8, size // 3))
    n_pos = min(len(pos), size - n_neg)
    return rng.sample(pos, n_pos) + rng.sample(neg, n_neg)


def write_csv(rows: list[tuple[str, str]], out: Path) -> None:
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["#", "Question", "Answer"])
        for i, (q, a) in enumerate(rows, 1):
            w.writerow([i, q, a])


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - I/O entrypoint
    p = argparse.ArgumentParser(prog="app.eval.generate")
    p.add_argument("--positives", type=int, default=250, help="target corpus-grounded questions")
    p.add_argument("--negatives", type=int, default=50, help="out-of-corpus (refusal) questions")
    p.add_argument(
        "--per-standard", type=int, default=3, help="distinct passages sampled per standard"
    )
    p.add_argument("--out", default=None, help="big benchmark set (default dataset/test.csv)")
    p.add_argument(
        "--gate-out",
        default=None,
        help="sampled deploy-gate subset (default dataset/test_gate.csv)",
    )
    p.add_argument("--gate-size", type=int, default=50, help="questions in the gate subset")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args(argv)

    settings = get_settings()
    base = settings.corpus_dir.parent
    out = Path(args.out) if args.out else base / "test.csv"
    gate_out = Path(args.gate_out) if args.gate_out else base / "test_gate.csv"

    print(
        f"Generating {args.positives} positives ({args.per_standard}/standard) + "
        f"{args.negatives} negatives → {out}",
        file=sys.stderr,
    )
    rows = build(
        settings, args.positives, args.negatives, args.per_standard, args.seed, args.workers
    )
    write_csv(rows, out)
    print(f"Wrote {len(rows)} rows to {out}", file=sys.stderr)

    gate = sample_gate(rows, args.gate_size, args.seed + 4)
    write_csv(gate, gate_out)
    print(f"Wrote {len(gate)}-row gate subset to {gate_out}", file=sys.stderr)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
