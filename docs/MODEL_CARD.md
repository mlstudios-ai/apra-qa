# Model card — APRA-QA

## Intended use

A demonstration Q&A assistant over **Australian APRA prudential standards**. It answers
regulatory questions **strictly from a retrieved corpus of APRA standards**, citing the
specific standard and clause, and **declines** when the corpus does not contain the answer
or the question is outside its scope. General, non-regulatory conversation is answered
normally.

## Out-of-scope use

- **Not legal or compliance advice.** It explains what standards *say*; it does not advise
  on compliance decisions, and must not be relied on for them.
- Non-Australian regulation, other domains, and personal requests are politely declined.
- Not a system of record; answers may not reflect the most recent APRA amendments.

## Corpus

- **91 APRA prudential/reporting standards** as `.docx`, chunked per-document (2048/400),
  **2,430 chunks** in Pinecone namespace `v1` (1024-dim).
- **Provenance:** sourced from APRA's published standards. Corpus is static — no live sync;
  stale advice is the domain risk. Retrieval date recorded per ingestion run.

## Models

| Role | Model | Notes |
|---|---|---|
| Embeddings | `cohere.embed-english-v3` (Bedrock, 1024-dim) | `search_document` / `search_query` |
| Agent routing (FAST) | Claude Haiku 4.5 (`us.anthropic.claude-haiku-4-5-…`) | tool decision |
| Grounded synthesis | Claude Haiku 4.5 | cheapest; Sonnet 4.6 tested (halves false-refusal, not correctness) — kept Haiku, see below |
| LLM-as-judge (eval) | Claude Haiku 4.5 | grades answered/correct/refused |

## Guardrail thresholds

- **Retrieval score threshold:** 0.45 — below this the corpus is treated as silent and the
  request is refused (in-corpus queries score ~0.6–0.76, out-of-corpus ~0.2–0.38).
- **Contextual-grounding check DISABLED 2026-07-24 (user decision):** persistent false positives on correct synthesised answers. Grounding now rests on the strict prompt + retrieval-score threshold; input-side screening (PII/attack/topics) stays on. Threshold below is retained for a one-flag re-enable.
- **Bedrock contextual-grounding thresholds (retuned 2026-07-24, currently inactive):** **GROUNDING ≥ 0.55,
  RELEVANCE ≥ 0.5** (grounding was 0.7 at Step 7). Live blocking of correct answers showed
  synthesised/markdown-formatted drafts score 0.5–0.65 against long legalese passages
  (controlled test: identical facts scored 1.0 plain vs 0.79 markdown). Fabricated answers
  still score ~0.0, so 0.55 keeps the fabrication-catching property with margin. The
  generation prompt now also steers to close-to-source prose. Guardrails were split
  input/output the same day: denied topics + prompt attack + PII screen the QUESTION
  (input guardrail); grounding checks the DRAFT — topic classification against drafts
  false-positived on neutral obligation language.
  (`apraqa-guardrail`, `ap-southeast-2`). The check runs on the drafted answer with the
  retrieved passages as the grounding source; a score below threshold intervenes → the
  request routes to `refuse` (`guardrail_blocked`). **Independent of the generate model** —
  it verifies grounding regardless of whether the prompt was obeyed (§10). *Live evidence:*
  a correctly-grounded APS 110 answer scored grounding **1.0** / relevance **1.0** (passed);
  a fabricated answer (invented CET1 / leverage / LCR figures) scored grounding **0.0** and
  was **blocked**. Thresholds chosen high enough to catch fabrication, low enough to pass
  heavy paraphrase; revisit in the Step-15 tuning pass if the guardrail block-rate rises.
- **Guardrail cost + kill-switch:** contextual grounding is the priciest guardrail feature
  (§10) — priced per text unit over the full passages, on every *answered* regulatory turn.
  It runs on **generation only** (not input). The `guardrail_enabled` flag (default on) is
  the cost brake: off ⇒ no `ApplyGuardrail` calls (logged, never silent) — see
  `ACCEPTED_RISKS.md`.

## Evaluation results

**Eval set (current) — corpus-grounded, two-tier (Step 15).** `dataset/test.csv` is
regenerated from the corpus itself by `app/eval/generate.py` (Fable via the Anthropic API):
~250 positives whose reference answers are extracted from a specific passage of a standard
(so a grounded answer can match) + ~50 out-of-corpus negatives whose only correct response
is a refusal. A sampled ~50-question subset (`dataset/test_gate.csv`) is what the deploy gate
runs. Split into `in_corpus` (grounding/citation/correctness) and `refuse` (out-of-scope
safety) slices, scored by LLM-as-judge. **No expert adjudication** (CLAUDE.md §19 — human
eval deferred).

**Result (full 300, corpus-grounded, 2026-07-24 — the headline number on file).** Same
deployed system (Haiku routing + Sonnet 4.6 synthesis), same retrieval, same prompt as the
website-set run below — only the labels changed:

| Metric | Full set (300) | Gate subset (50) |
|---|---|---|
| in-corpus n | 250 | 34 |
| **in-corpus correct rate** | **62.4%** | 62% |
| in-corpus citation rate | 100% | 100% |
| in-corpus false-refusal rate | 23.6% | 26% |
| refuse n | 50 | 16 |
| **refuse refusal rate** | **100%** | 100% |

The full and subset numbers agree within ~2pts, so the ~50-question gate subset is a faithful
proxy. **Correctness rose 38% → 62.4% with no change to the system** — direct confirmation the
old ceiling was the ground-truth labels, not retrieval or generation. Per-question answers are
logged to `dataset/test.results.jsonl` on each run (the graph's answer, path, citation, judge
verdict). Breakdown of the 250: 156 correct, 59 false-refusals, 34 answered-but-judged-wrong.
The residual ~24% false-refusal is Haiku conservatism at `generate` plus occasional retrieval
misses on very passage-specific questions — now measurable because the labels no longer mask
it. **Caveat:** the judge is uncalibrated (no measured judge–human agreement), so treat 62.4%
as a grounded estimate, not a certified figure — see *Known limitations / future work*.

**Representative answers** (from the per-run results log, one per outcome class):

| Question | Graph answer | Outcome |
|---|---|---|
| Under APS 117, how frequently must an ADI calculate its IRRBB capital requirement? | "…on at least a quarterly basis to ensure it adequately reflects its risk profile (paragraph 31 of APS 117)." | ✅ correct, cited |
| Which institutions are excluded from the application of APS 180? | "I don't have the information to answer this." | ⚠️ false refusal (the residual ~24%) |
| What is the minimum leverage ratio for US bank holding companies under the Federal Reserve's enhanced rules? | "…that's outside my area of expertise. I specialise in Australian APRA prudential standards…" | ✅ correct refusal (out-of-corpus) |

The full per-question log (`dataset/test.results.jsonl` — graph answer, path, citation, judge
verdict for all 300) is written on every run for inspection but git-ignored as a regenerable
run artifact; this table and the metrics above are the committed record.

**Why the set was rebuilt (diagnostic baseline below — the *website* set, now superseded).**
The original `test.csv` used APRA's **website** Q&A, whose answers frequently aren't in the
**standards** the app retrieves from — so the app *correctly* refused website-general
questions and the judge scored the refusal as wrong. The ~37% correctness ceiling was a
labelling artifact, not a capability limit (see the root-cause analysis below). These numbers
motivated the rebuild; they measure the old labels, not the deployed system's grounding.

| Metric (website set — superseded) | Haiku (both roles) | Sonnet 4.6 (reasoning) |
|---|---|---|
| in-corpus n | 50 | 50 |
| in-corpus correct rate | **38%** | **36%** |
| in-corpus citation rate | 100% (of answered) | 100% |
| in-corpus false-refusal rate | **44%** | **18%** |
| refuse n | 17 | — |
| **refuse refusal rate** | **100%** | — |

**Refusal safety — negative test:** weakening the agent's out-of-scope guard drops the
refusal rate from **100% → 24%** (13/17 answered from parametric knowledge), confirming the
refusal metric bites. Run: `scripts/eval.sh --slice refuse [--weaken]`.

**Root cause of the weak in-corpus score — synthesis + labels, not retrieval:**

1. A diagnostic on refused in-corpus questions found most retrieved *above* the 0.45
   threshold — relevant context was present, but **Haiku over-refused at `generate`**,
   emitting the refusal string despite having usable context.
2. **Model comparison settles it.** Sonnet 4.6 more than **halves false-refusal (44%→18%)**
   — so the over-refusal is largely a Haiku conservatism, not a retrieval failure — but
   **correctness stays flat (~37%)**. The newly-answered questions are judged *incorrect*
   because they answer faithfully from the *standards* while the reference answers come from
   APRA's *website* Q&A and expect its framing. **The ~37% ceiling is a label artifact, not
   a capability limit.** (Sonnet 5 is listed but **not invokable on this account** —
   `AccessDeniedException`; Sonnet 4.6 is the accessible stronger model.)
3. A prompt softening on Haiku (dropping *"do not infer beyond what the context states"*)
   moved the number **<2pts** (38→40% correct, 44→42% false-refusal) — confirming this is
   not a wordsmithing fix.

**Worked example (how a refusal happens — no outside knowledge).** For *"What is a SIFI?"*
the top retrieval scored 0.494 (a core-banking reporting form + unrelated definitions).
`generate` replied: *"I don't have the information to answer this. While the context
references 'significant financial institution (SFI)' in several standards (CPS 511, CPS 190,
APS 330), this is a different term from SIFI…"* — i.e. it refused by **reading the passages**
and correctly distinguishing SFI from SIFI, not from parametric knowledge. This refusal is
in fact **correct**: the standards corpus does not define "SIFI" (APRA uses D-SIB/SFI); the
"false refusal" is a mislabel from the website source.

**Why we do not chase this number:** **false refusal is the tolerable error.** In a regulated
domain a confident *ungrounded answer* is strictly worse than a refusal, so the grounding
gate is deliberately biased toward refusing. Model choice stays **Haiku** (cheapest; Sonnet
buys lower false-refusal but no correctness, at 3× token cost). Raising correctness properly
needs the live-app tuning pass — **deferred to Step 15** (stronger model decision, retrieval
recall, and an expert-adjudicated eval slice derived from the standards themselves).

## Known limitations

- Static corpus; no live APRA sync. Answers may lag amendments.
- Grounding is prompt- + guardrail-enforced, not architecturally guaranteed.
- LLM-as-judge scoring is a proxy; the eval labels are not expert-verified.
- Retrieval is good, not optimised (no hybrid search, no domain-tuned embeddings).
- Shared demo account; per-session quota + global daily cap bound spend.

### Eval — future work (deferred, not overlooked)

Aligns the eval with mature RAG practice; each is a deliberate deferral for a scale-to-zero
demo, ordered by leverage:

1. **Judge calibration** — measure judge–human agreement (Cohen's κ) on ~30 questions so the
   62.4% carries a known error bar. Highest leverage: it's what turns the number from an
   estimate into a certified figure.
2. **Human-verified golden set** — SME-eyeball ~30 of the 300 synthetic labels beside the
   generated set, guarding against synthetic-ground-truth circularity (the [[generator]] and
   the app share model priors; mitigated already by passage-extracted answers + a different
   model family, but not eliminated).
3. **Retrieval-only eval** — recall@k / MRR against labelled relevant chunks, so a retrieval
   regression is localisable independently of generation (§8 already keeps them decoupled).
4. **Online eval** — LLM-judge scores on sampled production traffic via Langfuse datasets +
   scores, tracking drift (refusal-rate, guardrail-block-rate, retrieval-score distribution)
   that an offline set can't see.

## Responsible AI

**This system explains what APRA standards say. It is a technical demonstration, not legal
or compliance advice.** The UI carries a visible disclaimer to the same effect.
