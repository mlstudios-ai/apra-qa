"""Load the corpus-grounded eval question set from dataset/test.csv (Step 15).

Each row is classified: a row whose reference answer is the refusal string is a `refuse`
case (the safety slice); everything else is `in_corpus`. The generator (app/eval/generate.py)
writes UTF-8; a hand- or Excel-edited file may be cp1252, so decoding tolerates both.
"""

import csv
import io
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


def _decode(raw: bytes, encoding: str | None) -> str:
    # Prefer UTF-8 (the generator's output); fall back to cp1252 for an Excel re-export.
    # cp1252 has a few undefined byte slots (e.g. 0x81), so a UTF-8 file decoded as cp1252
    # can hard-error rather than silently mojibake — hence UTF-8 must be tried first.
    for enc in [encoding] if encoding else ["utf-8", "cp1252"]:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def load_eval_set(path: Path, encoding: str | None = None) -> list[EvalQuestion]:
    text = _decode(Path(path).read_bytes(), encoding)
    questions: list[EvalQuestion] = []
    for row in csv.DictReader(io.StringIO(text)):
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
