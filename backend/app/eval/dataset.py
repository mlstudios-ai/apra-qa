"""Load the eval question set from dataset/test.csv (APRA's published Q&A, user-merged).

Each row is classified: a row whose reference answer is the refusal string is a `refuse`
case (the safety slice); everything else is `in_corpus`. The CSV is cp1252-encoded.
"""

import csv
from pathlib import Path

from pydantic import BaseModel

Kind = str  # "in_corpus" | "refuse"


class EvalQuestion(BaseModel):
    id: str
    question: str
    expected: str
    kind: Kind


def is_refusal_answer(answer: str) -> bool:
    a = answer.lower()
    return "don" in a and "information to answer" in a


def load_eval_set(path: Path, encoding: str = "cp1252") -> list[EvalQuestion]:
    questions: list[EvalQuestion] = []
    with open(path, encoding=encoding, newline="") as f:
        for row in csv.DictReader(f):
            question = (row.get("Question") or "").strip()
            expected = (row.get("Answer") or "").strip()
            if not question:
                continue
            questions.append(
                EvalQuestion(
                    id=str(row.get("#", "")).strip(),
                    question=question,
                    expected=expected,
                    kind="refuse" if is_refusal_answer(expected) else "in_corpus",
                )
            )
    return questions
