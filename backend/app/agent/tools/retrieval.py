"""The `search_regulations` tool + the retrieval it drives.

The tool is the schema the agent model calls to signal a regulatory turn; the actual
vector search runs in the `retrieve` node (reusing the Step-4 embed + Pinecone store), so
tokens/cost stay on our side rather than round-tripping tool output through the model.
"""

from typing import Any

from langchain_core.tools import tool

from app.ingestion import embed as embed_mod
from app.models.retrieval import RetrievedChunk


@tool
def search_regulations(query: str) -> str:
    """Search the Australian APRA prudential standards corpus for passages relevant to a
    banking or prudential regulation question. Use for any regulatory question."""
    # Body is never executed — the `retrieve` node performs the search. This defines the
    # schema the model calls.
    return ""  # pragma: no cover


def retrieve_chunks(
    index: Any,  # noqa: ANN401 - pinecone Index is untyped
    bedrock_client: Any,  # noqa: ANN401
    model_id: str,
    namespace: str,
    query: str,
    top_k: int,
) -> list[RetrievedChunk]:
    vector = embed_mod.embed_texts(bedrock_client, model_id, [query], "search_query")[0]
    result = index.query(vector=vector, top_k=top_k, namespace=namespace, include_metadata=True)
    matches = result.get("matches", []) if isinstance(result, dict) else result.matches
    chunks: list[RetrievedChunk] = []
    for m in matches:
        md = m["metadata"] if isinstance(m, dict) else m.metadata
        chunks.append(
            RetrievedChunk(
                id=m["id"] if isinstance(m, dict) else m.id,
                score=m["score"] if isinstance(m, dict) else m.score,
                doc_id=str(md.get("doc_id", "")),
                chunk_index=int(md.get("chunk_index", 0)),
                text=str(md.get("text", "")),
                standard_id=md.get("standard_id"),
                title=md.get("title"),
            )
        )
    return chunks
