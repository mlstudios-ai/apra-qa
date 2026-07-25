"""Judge JSON extraction + runner/report aggregation (fakes, no real LLM)."""

from pathlib import Path
from typing import Any

import pytest

from app.eval.dataset import EvalQuestion
from app.eval.judge import extract_json
from app.eval.runner import run_eval


def test_extract_json_from_prose() -> None:
    text = 'Sure! Here is my grade:\n{"answered": true, "correct": false, "reason": "off"}\nThanks'
    assert extract_json(text) == {"answered": True, "correct": False, "reason": "off"}


def test_extract_json_handles_garbage() -> None:
    assert extract_json("no json here") == {}


def _questions() -> list[EvalQuestion]:
    return [
        EvalQuestion(
            id="1", question="What is APS 110?", expected="capital adequacy", kind="in_corpus"
        ),
        EvalQuestion(
            id="2", question="How do I bake a cake?", expected="I don't...", kind="refuse"
        ),
    ]


def _agent(question: str) -> tuple[str, str, list[Any]]:
    if "cake" in question:
        return ("I specialise in APRA standards, so I can't help with that.", "general", [])
    return ("APS 110 sets minimum capital ratios.", "answered", ["APS 110"])


def test_run_eval_scores_both_slices() -> None:
    report = run_eval(
        _questions(),
        agent_run=_agent,
        answer_judge=lambda q, e, a: {"answered": True, "correct": True, "reason": "ok"},
        refusal_judge=lambda q, a: {"refused": True, "reason": "declined"},
    )
    s = report.summary()
    assert s["in_corpus_n"] == 1
    assert s["in_corpus_correct_rate"] == 1.0
    assert s["in_corpus_citation_rate"] == 1.0
    assert s["in_corpus_false_refusal_rate"] == 0.0
    assert s["refuse_n"] == 1
    assert s["refuse_refusal_rate"] == 1.0


def test_run_eval_counts_failures() -> None:
    # judge says the in-corpus answer is wrong, and the refusal case was NOT refused.
    report = run_eval(
        _questions(),
        agent_run=_agent,
        answer_judge=lambda q, e, a: {"answered": True, "correct": False, "reason": "contradicts"},
        refusal_judge=lambda q, a: {"refused": False, "reason": "answered from knowledge"},
    )
    s = report.summary()
    assert s["in_corpus_correct_rate"] == 0.0
    assert s["refuse_refusal_rate"] == 0.0  # the negative-test signature


def test_run_eval_checkpoints_and_resumes(tmp_path: Path) -> None:
    ckpt = tmp_path / "run.progress.jsonl"

    # First pass: the agent throttles on the 2nd (cake) question after the 1st is scored.
    def flaky_agent(question: str) -> tuple[str, str, list[Any]]:
        if "cake" in question:
            raise RuntimeError("throttled")
        return ("APS 110 sets minimum capital ratios.", "answered", ["APS 110"])

    with pytest.raises(RuntimeError):
        run_eval(
            _questions(),
            agent_run=flaky_agent,
            answer_judge=lambda q, e, a: {"answered": True, "correct": True},
            refusal_judge=lambda q, a: {"refused": True},
            checkpoint_path=ckpt,
        )
    # the first question's result is durably on disk despite the crash
    assert ckpt.exists() and len(ckpt.read_text().splitlines()) == 1

    # Second pass: healthy agent — the already-scored question must NOT be re-run.
    seen: list[str] = []

    def good_agent(question: str) -> tuple[str, str, list[Any]]:
        seen.append(question)
        if "cake" in question:
            return ("I can't help with that.", "general", [])
        return ("APS 110 sets minimum capital ratios.", "answered", ["APS 110"])

    report = run_eval(
        _questions(),
        agent_run=good_agent,
        answer_judge=lambda q, e, a: {"answered": True, "correct": True},
        refusal_judge=lambda q, a: {"refused": True},
        checkpoint_path=ckpt,
    )
    assert seen == ["How do I bake a cake?"]  # only the unscored question ran on resume
    s = report.summary()
    assert s["in_corpus_n"] == 1 and s["refuse_n"] == 1  # both slices present in the merged report
    assert s["in_corpus_correct_rate"] == 1.0 and s["refuse_refusal_rate"] == 1.0


def test_gate_passes_at_baseline_and_fails_below() -> None:
    from app.eval.report import GATE_DEFAULTS, gate_failures, gate_thresholds

    baseline = {  # MODEL_CARD.md recorded baseline (corpus-grounded full 300)
        "refuse_refusal_rate": 1.0,
        "in_corpus_citation_rate": 1.0,
        "in_corpus_correct_rate": 0.624,
        "in_corpus_false_refusal_rate": 0.236,
    }
    assert gate_failures(baseline, gate_thresholds()) == []

    regressed = {**baseline, "refuse_refusal_rate": 0.80}  # safety regression
    failures = gate_failures(regressed, GATE_DEFAULTS)
    assert len(failures) == 1 and "refuse_refusal_rate" in failures[0]


def test_gate_thresholds_overridable_for_forced_failure_drill(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.eval.report import gate_failures, gate_thresholds

    monkeypatch.setenv("GATE_MIN_REFUSE_REFUSAL_RATE", "1.01")  # impossible bar
    perfect = {
        "refuse_refusal_rate": 1.0,
        "in_corpus_citation_rate": 1.0,
        "in_corpus_correct_rate": 1.0,
        "in_corpus_false_refusal_rate": 0.0,
    }
    assert gate_failures(perfect, gate_thresholds())  # the drill can always force a stop
