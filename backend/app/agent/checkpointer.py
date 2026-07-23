"""DynamoDB checkpointer (CLAUDE.md §6 — persistence without always-on cost).

Implements ``BaseCheckpointSaver`` directly: the community package
(langgraph-checkpoint-dynamodb) targets langgraph 0.2.x and has not been released since
2024-12 — incompatible with the langgraph 1.x / checkpoint 4.x interface used here
(checked 2026-07-23; the langfuse v2-vs-v4 lesson applied before pinning).

Single on-demand table, one item per checkpoint and per pending write:

    pk = thread_id
    sk = "{checkpoint_ns}#c#{checkpoint_id}"                     checkpoint
    sk = "{checkpoint_ns}#w#{checkpoint_id}#{task_id}#{idx}"     pending write

Checkpoint ids are uuid6 — time-ordered lexicographically — so "latest checkpoint" is a
single descending Query. Items carry an ``expires_at`` TTL (demo conversations don't need
to outlive the session quota window). Sync-only: the API invokes the graph synchronously.

Payload note: a checkpoint stores the full graph state (~tens of KB with retrieved
chunks) per superstep; well under DynamoDB's 400KB item cap at our chunk sizes, and the
turn_reset() in the agent node keeps per-turn fields from accumulating.
"""

from collections.abc import Iterator, Sequence
from time import time
from typing import Any

from boto3.dynamodb.types import Binary
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    WRITES_IDX_MAP,
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    get_checkpoint_id,
    get_checkpoint_metadata,
)
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

# Our Pydantic types that legitimately live inside checkpointed state. Registered
# explicitly so deserialization stays allowed when langgraph turns the current
# "unregistered type" deprecation warning into an error.
ALLOWED_STATE_TYPES: list[tuple[str, ...]] = [
    ("app.models.retrieval", "RetrievedChunk"),
    ("app.models.retrieval", "Citation"),
]


def state_serializer() -> JsonPlusSerializer:
    return JsonPlusSerializer(allowed_msgpack_modules=ALLOWED_STATE_TYPES)


def make_checkpointer(settings: Any) -> "DynamoDBSaver | None":  # pragma: no cover - I/O wiring
    """DynamoDB saver when a table is configured (Lambda); None => caller falls back to
    the in-memory saver (local dev)."""
    if not settings.ddb_checkpointer_table:
        return None
    import boto3

    table = boto3.resource("dynamodb", region_name=settings.aws_region).Table(
        settings.ddb_checkpointer_table
    )
    return DynamoDBSaver(table, ttl_seconds=settings.checkpoint_ttl_seconds)


def _configurable(config: RunnableConfig) -> tuple[str, str]:
    conf = config["configurable"]
    return str(conf["thread_id"]), str(conf.get("checkpoint_ns", ""))


def _as_bytes(value: Any) -> bytes:
    return bytes(value) if isinstance(value, Binary) else value


class DynamoDBSaver(BaseCheckpointSaver[str]):
    """Checkpoint persistence in a single DynamoDB table (see module docstring)."""

    def __init__(self, table: Any, *, ttl_seconds: int = 0) -> None:
        super().__init__(serde=state_serializer())
        self._table = table
        self._ttl_seconds = ttl_seconds

    # -- helpers -------------------------------------------------------------------

    def _item_base(self, pk: str, sk: str) -> dict[str, Any]:
        item: dict[str, Any] = {"pk": pk, "sk": sk}
        if self._ttl_seconds:
            item["expires_at"] = int(time()) + self._ttl_seconds
        return item

    def _query(
        self, pk: str, sk_prefix: str | None, *, descending: bool = False, **kwargs: Any
    ) -> list[dict[str, Any]]:
        from boto3.dynamodb.conditions import Key

        condition = Key("pk").eq(pk)
        if sk_prefix:  # DynamoDB rejects begins_with(""); None/"" = the whole partition
            condition = condition & Key("sk").begins_with(sk_prefix)
        items: list[dict[str, Any]] = []
        params: dict[str, Any] = {
            "KeyConditionExpression": condition,
            "ScanIndexForward": not descending,
            **kwargs,
        }
        while True:
            page = self._table.query(**params)
            items.extend(page.get("Items", []))
            if "LastEvaluatedKey" not in page or "Limit" in params:
                return items
            params["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _pending_writes(self, pk: str, ns: str, checkpoint_id: str) -> list[tuple[str, str, Any]]:
        items = self._query(pk, f"{ns}#w#{checkpoint_id}#")
        return [
            (
                str(i["task_id"]),
                str(i["channel"]),
                self.serde.loads_typed((str(i["type"]), _as_bytes(i["value"]))),
            )
            for i in items
        ]

    def _to_tuple(self, item: dict[str, Any], thread_id: str, ns: str) -> CheckpointTuple:
        checkpoint_id = str(item["checkpoint_id"])
        parent_id = item.get("parent_checkpoint_id")
        return CheckpointTuple(
            config={
                "configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": ns,
                    "checkpoint_id": checkpoint_id,
                }
            },
            checkpoint=self.serde.loads_typed((str(item["type"]), _as_bytes(item["checkpoint"]))),
            metadata=self.serde.loads_typed(
                (str(item["metadata_type"]), _as_bytes(item["metadata"]))
            ),
            parent_config=(
                {
                    "configurable": {
                        "thread_id": thread_id,
                        "checkpoint_ns": ns,
                        "checkpoint_id": str(parent_id),
                    }
                }
                if parent_id
                else None
            ),
            pending_writes=self._pending_writes(str(item["pk"]), ns, checkpoint_id),
        )

    # -- BaseCheckpointSaver interface ---------------------------------------------

    def get_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id, ns = _configurable(config)
        checkpoint_id = get_checkpoint_id(config)
        if checkpoint_id:
            got = self._table.get_item(Key={"pk": thread_id, "sk": f"{ns}#c#{checkpoint_id}"})
            item = got.get("Item")
        else:
            items = self._query(thread_id, f"{ns}#c#", descending=True, Limit=1)
            item = items[0] if items else None
        return self._to_tuple(item, thread_id, ns) if item else None

    def list(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,  # noqa: A002 - interface name
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> Iterator[CheckpointTuple]:
        if config is None:  # listing across threads is unsupported (and unused here)
            return
        thread_id, ns = _configurable(config)
        items = self._query(thread_id, f"{ns}#c#", descending=True)
        before_id = get_checkpoint_id(before) if before else None
        emitted = 0
        for item in items:
            if before_id and str(item["checkpoint_id"]) >= before_id:
                continue
            tup = self._to_tuple(item, thread_id, ns)
            if filter and any(tup.metadata.get(k) != v for k, v in filter.items()):
                continue
            yield tup
            emitted += 1
            if limit is not None and emitted >= limit:
                return

    def put(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,  # noqa: ARG002 - stored inside checkpoint
    ) -> RunnableConfig:
        thread_id, ns = _configurable(config)
        checkpoint_id = checkpoint["id"]
        ckpt_type, ckpt_bytes = self.serde.dumps_typed(checkpoint)
        meta_type, meta_bytes = self.serde.dumps_typed(get_checkpoint_metadata(config, metadata))
        item = {
            **self._item_base(thread_id, f"{ns}#c#{checkpoint_id}"),
            "checkpoint_id": checkpoint_id,
            "type": ckpt_type,
            "checkpoint": ckpt_bytes,
            "metadata_type": meta_type,
            "metadata": meta_bytes,
        }
        parent_id = get_checkpoint_id(config)
        if parent_id:
            item["parent_checkpoint_id"] = parent_id
        self._table.put_item(Item=item)
        return {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": ns,
                "checkpoint_id": checkpoint_id,
            }
        }

    def put_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",  # noqa: ARG002 - not needed for retrieval
    ) -> None:
        thread_id, ns = _configurable(config)
        checkpoint_id = get_checkpoint_id(config)
        for idx, (channel, value) in enumerate(writes):
            write_idx = WRITES_IDX_MAP.get(channel, idx)
            value_type, value_bytes = self.serde.dumps_typed(value)
            self._table.put_item(
                Item={
                    **self._item_base(
                        thread_id, f"{ns}#w#{checkpoint_id}#{task_id}#{write_idx:06d}"
                    ),
                    "task_id": task_id,
                    "channel": channel,
                    "type": value_type,
                    "value": value_bytes,
                }
            )

    def delete_thread(self, thread_id: str) -> None:
        # pk = thread_id, so one query finds every namespace's items for the thread.
        items = self._query(thread_id, None)
        with self._table.batch_writer() as batch:
            for item in items:
                batch.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})
