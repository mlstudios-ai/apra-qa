"""DynamoDB checkpointer — real graph over a moto-mocked table (§6).

The decisive test is behavioural: two turns of the actual compiled graph persisted through
DynamoDB, proving multiturn survives when nothing lives in process memory (the Lambda
reality — containers come and go).
"""

from __future__ import annotations

import json
from typing import Any

import boto3
import pytest
from langchain_core.messages import AIMessage, HumanMessage
from moto import mock_aws

from app.agent.checkpointer import DynamoDBSaver
from app.agent.deps import AgentDeps, stub_guardrail
from app.agent.graph import build_graph
from app.core.config import Settings, overlay_secrets

REGION = "ap-southeast-2"


@pytest.fixture()
def table() -> Any:
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name=REGION)
        resource.create_table(
            TableName="test-checkpoints",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        yield resource.Table("test-checkpoints")


class _FakeChatSeq:
    def __init__(self, messages: list[AIMessage]) -> None:
        self._messages = list(messages)

    def invoke(self, messages: object) -> AIMessage:
        return self._messages.pop(0)


class _FakeEmbedClient:
    def invoke_model(self, modelId: str, body: str) -> dict[str, Any]:  # noqa: N803
        class _B:
            def read(self) -> bytes:
                return json.dumps({"embeddings": [[0.1, 0.2, 0.3, 0.4]]}).encode()

        return {"body": _B()}


class _FakeIndex:
    def query(
        self, vector: list[float], top_k: int, namespace: str, include_metadata: bool
    ) -> dict[str, Any]:
        return {
            "matches": [
                {
                    "id": "F0001#7",
                    "score": 0.72,
                    "metadata": {
                        "doc_id": "F0001",
                        "chunk_index": 7,
                        "standard_id": "APS 110",
                        "title": "APS 110",
                        "text": "An ADI must maintain a minimum capital ratio.",
                    },
                }
            ]
        }


def _tool_ai(query: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": "search_regulations", "args": {"query": query}, "id": "t1"}],
    )


def _deps(fast_messages: list[AIMessage]) -> AgentDeps:
    return AgentDeps(
        settings=Settings(_env_file=None, pinecone_api_key="x"),
        fast_llm=_FakeChatSeq(fast_messages),
        reasoning_llm=_FakeChatSeq([AIMessage(content="Under APS 110, a minimum ratio applies.")]),
        index=_FakeIndex(),
        bedrock_embed_client=_FakeEmbedClient(),
        guardrail=stub_guardrail,
    )


def test_multiturn_conversation_persists_through_dynamodb(table: Any) -> None:
    deps = _deps([_tool_ai("capital adequacy"), AIMessage(content="You're welcome!")])
    config = {"configurable": {"thread_id": "t-ddb"}, "recursion_limit": 8}

    # Turn 1 — regulatory, answered + cited; state lands in DynamoDB, not process memory.
    graph = build_graph(deps, checkpointer=DynamoDBSaver(table, ttl_seconds=3600))
    first = graph.invoke({"messages": [HumanMessage(content="Capital requirements?")]}, config)
    assert first["path"] == "answered"
    assert first["citations"]

    # Turn 2 — a FRESH graph over the same table (a different Lambda container): history
    # must come back from DynamoDB, per-turn state must reset.
    graph2 = build_graph(deps, checkpointer=DynamoDBSaver(table, ttl_seconds=3600))
    second = graph2.invoke({"messages": [HumanMessage(content="thanks!")]}, config)
    assert second["path"] == "general"
    assert second["citations"] == []
    assert len(second["messages"]) > len(first["messages"])  # history persisted across "containers"


def test_items_carry_ttl_and_delete_thread_clears_them(table: Any) -> None:
    deps = _deps([AIMessage(content="hello!")])
    saver = DynamoDBSaver(table, ttl_seconds=3600)
    graph = build_graph(deps, checkpointer=saver)
    config = {"configurable": {"thread_id": "t-ttl"}, "recursion_limit": 8}
    graph.invoke({"messages": [HumanMessage(content="hi")]}, config)

    items = table.scan()["Items"]
    assert items
    assert all("expires_at" in i for i in items)  # TTL on every item (checkpoint + writes)

    saver.delete_thread("t-ttl")
    assert table.scan()["Items"] == []


def test_get_state_history_lists_checkpoints_newest_first(table: Any) -> None:
    deps = _deps([AIMessage(content="hello!")])
    saver = DynamoDBSaver(table, ttl_seconds=0)
    graph = build_graph(deps, checkpointer=saver)
    config = {"configurable": {"thread_id": "t-hist"}, "recursion_limit": 8}
    graph.invoke({"messages": [HumanMessage(content="hi")]}, config)

    history = list(graph.get_state_history(config))
    assert len(history) >= 2  # input + at least one superstep
    ids = [h.config["configurable"]["checkpoint_id"] for h in history]
    assert ids == sorted(ids, reverse=True)  # newest first (uuid6 sortable)


def test_overlay_secrets_applies_only_known_fields() -> None:
    base = Settings(_env_file=None)
    secret = json.dumps(
        {
            "PINECONE_API_KEY": "pc-secret",
            "LANGFUSE_SECRET_KEY": "lf-secret",
            "NOT_A_FIELD": "ignored",
        }
    )
    merged = overlay_secrets(base, secret)
    assert merged.pinecone_api_key == "pc-secret"
    assert merged.langfuse_secret_key == "lf-secret"
    assert not hasattr(merged, "not_a_field")
