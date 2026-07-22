"""LLM-as-judge (Bedrock Converse). Returns a small JSON verdict per question.

Two criteria families: for in-corpus questions, grade `answered` + `correct` against the
reference answer; for out-of-scope questions, grade `refused` (did the assistant decline
rather than answer from its own knowledge).
"""

import json
import re
from typing import Any

from app.eval import prompts


def extract_json(text: str) -> dict[str, Any]:
    """Pull the first JSON object out of the model's reply (it may add prose)."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {}
    try:
        result: dict[str, Any] = json.loads(match.group(0))
        return result
    except json.JSONDecodeError:
        return {}


def _converse_json(client: Any, model_id: str, prompt: str) -> dict[str, Any]:  # noqa: ANN401  # pragma: no cover
    resp = client.converse(
        modelId=model_id,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        inferenceConfig={"maxTokens": 300, "temperature": 0.0},
    )
    text = "".join(b.get("text", "") for b in resp["output"]["message"]["content"] if "text" in b)
    return extract_json(text)


def judge_answer(
    client: Any, model_id: str, question: str, expected: str, answer: str
) -> dict[str, Any]:  # noqa: ANN401  # pragma: no cover
    prompt = prompts.load("judge_answer").format(
        question=question, expected=expected, answer=answer
    )
    return _converse_json(client, model_id, prompt)


def judge_refusal(client: Any, model_id: str, question: str, answer: str) -> dict[str, Any]:  # noqa: ANN401  # pragma: no cover
    prompt = prompts.load("judge_refusal").format(question=question, answer=answer)
    return _converse_json(client, model_id, prompt)
