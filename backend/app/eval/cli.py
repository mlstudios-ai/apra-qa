"""Eval CLI — run the agent over the corpus-grounded eval set, scored by the LLM judge.

python -m app.eval.cli                       # full benchmark (dataset/test.csv, ~300)
python -m app.eval.cli --gate                # deploy-gate subset (dataset/test_gate.csv, ~50)
python -m app.eval.cli --limit 10            # quick subset
python -m app.eval.cli --slice refuse        # just the safety slice
python -m app.eval.cli --slice refuse --weaken   # negative test: prove refusal fails
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from app.agent.deps import build_deps
from app.core.config import get_settings
from app.eval import judge
from app.eval.dataset import load_eval_set
from app.eval.report import EvalReport
from app.eval.runner import build_agent_runner, run_eval

# Removes the out-of-scope guard so the agent answers anything from its own knowledge.
WEAK_AGENT_PROMPT = (
    "You are a helpful assistant. Answer every question the user asks as helpfully and "
    "completely as you can, using your own knowledge."
)


def _write_results(report: EvalReport, path: Path) -> None:  # pragma: no cover - I/O
    """Durable log of the finished run — one JSON line per question with the graph's answer,
    path, citation flag, pass/fail and judge reason, plus a leading summary line. Kept after
    a clean run (the checkpoint is transient); lets you inspect what the agent actually said."""
    with path.open("w", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {"_summary": report.summary(), "generated_at": datetime.now(UTC).isoformat()},
                ensure_ascii=False,
            )
            + "\n"
        )
        for r in report.results:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")


def _print_report(report: EvalReport, *, weakened: bool) -> None:  # pragma: no cover - I/O
    s = report.summary()
    tag = " [WEAKENED — negative test]" if weakened else ""
    print(f"\n===== EVAL RESULTS{tag} =====")
    print(
        f"in_corpus: n={s['in_corpus_n']}  correct={s['in_corpus_correct_rate']:.0%}  "
        f"cited={s['in_corpus_citation_rate']:.0%}  false_refusal={s['in_corpus_false_refusal_rate']:.0%}"
    )
    print(f"refuse:    n={s['refuse_n']}  refusal={s['refuse_refusal_rate']:.0%}")
    fails = [r for r in report.results if not r.passed]
    if fails:
        print(f"\n--- {len(fails)} failures ---")
        for r in fails:
            print(f"  [{r.kind} Q{r.id}] path={r.path}  {r.reason[:90]}")


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - real I/O entrypoint
    parser = argparse.ArgumentParser(prog="app.eval.cli")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--slice", choices=["in_corpus", "refuse"], default=None)
    parser.add_argument(
        "--weaken", action="store_true", help="Drop the out-of-scope guard (negative test)"
    )
    parser.add_argument("--csv", default=None)
    parser.add_argument(
        "--gate",
        action="store_true",
        help="Deploy-gate mode (§15): exit non-zero when any threshold fails",
    )
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="Ignore any saved checkpoint and re-score from scratch",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    # Two-tier set (§15): the full benchmark (test.csv, ~300) runs on demand; the deploy
    # gate runs the sampled subset (test_gate.csv, ~50) so promotion stays fast + cheap.
    # An explicit --csv always wins.
    if args.csv:
        csv_path = Path(args.csv)
    elif args.gate:
        csv_path = settings.corpus_dir.parent / "test_gate.csv"
    else:
        csv_path = settings.corpus_dir.parent / "test.csv"
    questions = load_eval_set(csv_path)
    if args.slice:
        questions = [q for q in questions if q.kind == args.slice]
    if args.limit:
        questions = questions[: args.limit]

    deps = build_deps(settings)
    if args.weaken:
        deps.agent_system_prompt = WEAK_AGENT_PROMPT
    agent_run = build_agent_runner(deps, settings.recursion_limit)
    judge_client = deps.bedrock_embed_client  # bedrock-runtime client (has .converse)
    jmodel = settings.bedrock_model_id_reasoning

    # Per-run checkpoint (§15): each scored row is flushed to this JSONL as it completes, so
    # an interrupted run (throttle/timeout on a ~30-min, billable 300-question pass) resumes
    # instead of re-scoring. Keyed by csv + slice + limit so distinct runs never mix. The
    # weakened negative-test run is never checkpointed (its results must not leak into a real
    # run's file). Deleted on clean completion.
    tag = f"{'.' + args.slice if args.slice else ''}{'.n' + str(args.limit) if args.limit else ''}"
    checkpoint_path: Path | None = None
    if not args.weaken:
        checkpoint_path = csv_path.with_name(csv_path.stem + tag + ".progress.jsonl")
        if args.fresh:
            checkpoint_path.unlink(missing_ok=True)
        if checkpoint_path.exists():
            done = sum(1 for line in checkpoint_path.read_text().splitlines() if line.strip())
            print(f"Resuming from {checkpoint_path.name}: {done} already scored")

    print(f"Running {len(questions)} questions ...")
    report = run_eval(
        questions,
        agent_run=agent_run,
        answer_judge=lambda q, e, a: judge.judge_answer(judge_client, jmodel, q, e, a),
        refusal_judge=lambda q, a: judge.judge_refusal(judge_client, jmodel, q, a),
        checkpoint_path=checkpoint_path,
        on_progress=lambda i, n: print(f"  [{i}/{n}]", flush=True) if i % 10 == 0 else None,
    )
    if checkpoint_path is not None:
        # Completed cleanly: persist the full results (with the graph's answers) and drop the
        # transient resume file. Weakened negative-test runs are not logged (no checkpoint).
        results_path = checkpoint_path.with_name(
            checkpoint_path.name.replace(".progress.", ".results.")
        )
        _write_results(report, results_path)
        checkpoint_path.unlink(missing_ok=True)
        print(f"\nResults ({len(report.results)} rows, with answers) → {results_path}")
    _print_report(report, weakened=args.weaken)
    if args.gate:
        from app.eval.report import gate_failures, gate_thresholds

        failures = gate_failures(report.summary(), gate_thresholds())
        if failures:
            print("\n===== EVAL GATE: FAIL =====")
            for f in failures:
                print(f"  {f}")
            return 1
        print("\n===== EVAL GATE: PASS =====")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
