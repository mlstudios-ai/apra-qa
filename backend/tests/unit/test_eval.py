"""Judge JSON extraction + runner/report aggregation (fakes, no real LLM)."""

from typing import Any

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
