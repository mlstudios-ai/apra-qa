"""cite node — attach standard id + clause references to the response payload (CLAUDE.md §6)."""

from collections import defaultdict
from typing import Any

from app.agent.state import AgentState
from app.models.retrieval import Citation, RetrievedChunk


def build_citations(chunks: list[RetrievedChunk]) -> list[Citation]:
    """One citation per source document, listing the chunk indexes used, ordered."""
    by_doc: dict[str, list[RetrievedChunk]] = defaultdict(list)
    for chunk in chunks:
        by_doc[chunk.doc_id].append(chunk)
    citations: list[Citation] = []
    for doc_id, doc_chunks in by_doc.items():
        first = doc_chunks[0]
        citations.append(
            Citation(
                doc_id=doc_id,
                standard_id=first.standard_id,
                title=first.title,
                chunk_indexes=sorted(c.chunk_index for c in doc_chunks),
            )
        )
    return citations


def cite_node(state: AgentState, deps: Any) -> dict[str, Any]:  # noqa: ANN401, ARG001
    citations = build_citations(state.get("retrieved", []))
    return {"citations": citations, "answer": state.get("draft", ""), "path": "answered"}
