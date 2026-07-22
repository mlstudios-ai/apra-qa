"""reorder node — reassemble chunks sharing a doc_id into chunk_index order (CLAUDE.md §8).

Sequential provisions must read as sequential provisions before generation, not in
similarity order.
"""

from collections import defaultdict
from typing import Any

from app.agent.state import AgentState
from app.models.retrieval import RetrievedChunk


def reorder_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401, ARG001
    by_doc: dict[str, list[RetrievedChunk]] = defaultdict(list)
    for chunk in state.get("retrieved", []):
        by_doc[chunk.doc_id].append(chunk)

    parts: list[str] = []
    for doc_id, chunks in by_doc.items():
        chunks.sort(key=lambda c: c.chunk_index)
        header = chunks[0].standard_id or doc_id
        body = "\n".join(c.text for c in chunks)
        parts.append(f"[{header}]\n{body}")

    return {"context": "\n\n".join(parts)}
