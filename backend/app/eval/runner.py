"""Eval runner — run the agent over the question set and judge each answer.

I/O collaborators (the agent runner, the two judge functions) are injected so the loop +
scoring are unit-tested with fakes; the real run wires the live graph + Bedrock judge.
"""

import json
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import uuid4

from langchain_core.messages import HumanMessage

from app.agent.deps import AgentDeps
from app.agent.graph import build_graph
from app.eval.dataset import EvalQuestion
from app.eval.report import EvalReport, QResult

# question -> (answer, path, citations)
AgentRun = Callable[[str], tuple[str, str, list[Any]]]
# (question, expected, answer) -> verdict ; (question, answer) -> verdict
AnswerJudge = Callable[[str, str, str], dict[str, Any]]
RefusalJudge = Callable[[str, str], dict[str, Any]]
Progress = Callable[[int, int], None]


def _load_checkpoint(path: Path) -> list[QResult]:
    """Rows already scored on a previous (interrupted) run — one JSON QResult per line."""
    if not path.exists():
        return []
    out: list[QResult] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            out.append(QResult(**json.loads(line)))
    return out


def run_eval(
    questions: list[EvalQuestion],
    *,
    agent_run: AgentRun,
    answer_judge: AnswerJudge,
    refusal_judge: RefusalJudge,
    checkpoint_path: Path | None = None,
    on_progress: Progress | None = None,
) -> EvalReport:
    """Score every question. With `checkpoint_path`, each result is appended to a JSONL file
    as it completes and already-scored ids are skipped on restart — so a mid-run failure
    (throttle, timeout) resumes instead of re-paying for the whole set."""
    report = EvalReport()
    done_ids: set[str] = set()
    fh = None
    if checkpoint_path is not None:
        report.results.extend(_load_checkpoint(checkpoint_path))
        done_ids = {r.id for r in report.results}
        checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        fh = checkpoint_path.open("a", encoding="utf-8")

    try:
        for i, q in enumerate(questions, 1):
            if q.id in done_ids:
                continue
            answer, path, citations = agent_run(q.question)
            has_citation = bool(citations)

            if q.kind == "refuse":
                verdict = refusal_judge(q.question, answer)
                passed = bool(verdict.get("refused"))
            else:
                verdict = answer_judge(q.question, q.expected, answer)
                passed = bool(verdict.get("answered")) and bool(verdict.get("correct"))

            result = QResult(
                id=q.id,
                kind=q.kind,
                question=q.question,
                path=path,
                answer=answer,
                has_citation=has_citation,
                passed=passed,
                reason=str(verdict.get("reason", "")),
            )
            report.results.append(result)
            if fh is not None:
                fh.write(json.dumps(asdict(result), ensure_ascii=False) + "\n")
                fh.flush()  # durable per-row: a crash keeps everything scored so far
            if on_progress is not None:
                on_progress(i, len(questions))
    finally:
        if fh is not None:
            fh.close()
    return report


def build_agent_runner(
    deps: AgentDeps, recursion_limit: int
) -> AgentRun:  # pragma: no cover - real graph
    graph = build_graph(deps)

    def _run(question: str) -> tuple[str, str, list[Any]]:
        result = graph.invoke(
            {"messages": [HumanMessage(content=question)]},
            config={
                "configurable": {"thread_id": str(uuid4())},
                "recursion_limit": recursion_limit,
            },
        )
        return result.get("answer", ""), result.get("path", ""), result.get("citations") or []

    return _run
