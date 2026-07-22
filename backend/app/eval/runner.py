"""Eval runner — run the agent over the question set and judge each answer.

I/O collaborators (the agent runner, the two judge functions) are injected so the loop +
scoring are unit-tested with fakes; the real run wires the live graph + Bedrock judge.
"""

from collections.abc import Callable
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


def run_eval(
    questions: list[EvalQuestion],
    *,
    agent_run: AgentRun,
    answer_judge: AnswerJudge,
    refusal_judge: RefusalJudge,
) -> EvalReport:
    report = EvalReport()
    for q in questions:
        answer, path, citations = agent_run(q.question)
        has_citation = bool(citations)

        if q.kind == "refuse":
            verdict = refusal_judge(q.question, answer)
            passed = bool(verdict.get("refused"))
        else:
            verdict = answer_judge(q.question, q.expected, answer)
            passed = bool(verdict.get("answered")) and bool(verdict.get("correct"))

        report.results.append(
            QResult(
                id=q.id,
                kind=q.kind,
                question=q.question,
                path=path,
                answer=answer,
                has_citation=has_citation,
                passed=passed,
                reason=str(verdict.get("reason", "")),
            )
        )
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
