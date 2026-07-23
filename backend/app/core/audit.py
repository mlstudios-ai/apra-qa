"""Audit trail (CLAUDE.md §17) — one DynamoDB record per query.

Timestamp, session, question, retrieved chunk ids, model path, latency, guardrail
verdict, response, correlation id. Question/response text lives HERE, not in logs (§16).
Retention is enforced with a TTL (settings.audit_retention_days). Disabled when no table
is configured (local dev).
"""

from __future__ import annotations

import logging
import time
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)


class AuditStore:
    def __init__(self, table: Any, settings: Settings) -> None:
        self._table = table
        self._settings = settings

    def record(
        self,
        *,
        session_id: str,
        correlation_id: str,
        question: str,
        final_state: dict[str, Any],
        latency_ms: int,
    ) -> None:
        """Best-effort write — an audit failure must never break the user response,
        but it must be visible in logs."""
        retrieved = final_state.get("retrieved") or []
        try:
            self._table.put_item(
                Item={
                    "pk": f"audit#{time.strftime('%Y-%m-%d', time.gmtime())}",
                    "sk": f"{int(time.time() * 1000)}#{correlation_id}",
                    "session_id": session_id,
                    "correlation_id": correlation_id,
                    "question": question,
                    "answer": final_state.get("answer", ""),
                    "path": final_state.get("path", ""),
                    "chunk_ids": [getattr(c, "id", None) for c in retrieved],
                    "guardrail_action": final_state.get("guardrail_action"),
                    "grounding_score": _num(final_state.get("grounding_score")),
                    "relevance_score": _num(final_state.get("relevance_score")),
                    "latency_ms": latency_ms,
                    "expires_at": int(time.time()) + self._settings.audit_retention_days * 86400,
                }
            )
        except Exception:  # noqa: BLE001 - §17 vs availability: log loudly, don't fail the request
            logger.exception("audit write failed", extra={"correlation_id": correlation_id})


def _num(value: Any) -> Any:
    """DynamoDB rejects float; store numeric scores as Decimal strings."""
    from decimal import Decimal

    return Decimal(str(value)) if isinstance(value, float) else value


def make_audit_store(settings: Settings) -> AuditStore | None:  # pragma: no cover - wiring
    if not settings.ddb_audit_table:
        return None
    import boto3

    table = boto3.resource("dynamodb", region_name=settings.aws_region).Table(
        settings.ddb_audit_table
    )
    return AuditStore(table, settings)
