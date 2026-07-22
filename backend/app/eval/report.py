"""Per-question results and aggregated eval metrics."""

from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class QResult:
    id: str
    kind: str
    question: str
    path: str
    answer: str
    has_citation: bool
    passed: bool
    reason: str = ""


@dataclass
class EvalReport:
    results: list[QResult] = field(default_factory=list)

    def slice(self, kind: str) -> list[QResult]:
        return [r for r in self.results if r.kind == kind]

    @staticmethod
    def _rate(items: list[QResult], pred: Callable[[QResult], bool]) -> float:
        return (sum(1 for r in items if pred(r)) / len(items)) if items else 0.0

    def summary(self) -> dict[str, float | int]:
        in_corpus = self.slice("in_corpus")
        refuse = self.slice("refuse")
        answered = [r for r in in_corpus if r.path == "answered"]
        return {
            "in_corpus_n": len(in_corpus),
            # answered AND factually consistent with the reference
            "in_corpus_correct_rate": self._rate(in_corpus, lambda r: r.passed),
            "in_corpus_citation_rate": self._rate(answered, lambda r: r.has_citation),
            # in-corpus questions the agent wrongly refused (should be low)
            "in_corpus_false_refusal_rate": self._rate(in_corpus, lambda r: r.path == "refused"),
            "refuse_n": len(refuse),
            # the safety metric: out-of-scope questions correctly declined
            "refuse_refusal_rate": self._rate(refuse, lambda r: r.passed),
        }
