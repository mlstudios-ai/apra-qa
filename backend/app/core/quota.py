"""Session quota + global daily spend cap (CLAUDE.md §12, §13).

Two independent brakes, both in DynamoDB (on-demand, TTL'd):

- **Session quota** — 50 questions per server-issued session, 24h TTL. Every visitor is
  the same Cognito user (§12), so this bounds one browser session's usage, not total
  spend. Atomic conditional decrement: no read-then-write race.
- **Global daily cap** — THE real spend protection. A per-UTC-day accumulator of
  estimated cost; checked BEFORE any model call. Estimation is deliberately
  conservative-high (chars/4 tokens at a blended price) so the cap fires early.

Both tables share the key schema pk/sk with the checkpointer table for operational
sameness. When no quota table is configured (local dev), checks pass and record nothing.
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from app.core.config import Settings

_DAY_SECONDS = 86400


@dataclass
class SessionQuota:
    session_id: str
    remaining: int


class QuotaExceeded(Exception):
    """Session question quota exhausted — mapped to 429 with a clear explanation."""


class DailyCapExceeded(Exception):
    """Global daily spend cap reached — mapped to the 'demo limit reached' response."""


def _today() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())


def estimate_cost_usd(text_in: str, text_out: str, settings: Settings) -> float:
    tokens = (len(text_in) + len(text_out)) / 4  # rough chars->tokens
    return (tokens / 1000) * settings.cost_per_1k_tokens_usd


class QuotaStore:
    """DynamoDB-backed quota + cap operations. `table` is a boto3 Table resource."""

    def __init__(self, table: Any, settings: Settings) -> None:
        self._table = table
        self._settings = settings

    # -- session quota ---------------------------------------------------------------

    def create_session(self) -> SessionQuota:
        session_id = uuid.uuid4().hex
        self._table.put_item(
            Item={
                "pk": f"session#{session_id}",
                "sk": "quota",
                "remaining": self._settings.session_question_quota,
                "expires_at": int(time.time()) + self._settings.session_ttl_seconds,
            }
        )
        return SessionQuota(session_id, self._settings.session_question_quota)

    def consume_question(self, session_id: str) -> int:
        """Atomically decrement; returns remaining. Raises QuotaExceeded at zero or on
        an unknown/expired session (an invented session id must not mint free quota)."""
        from botocore.exceptions import ClientError

        try:
            resp = self._table.update_item(
                Key={"pk": f"session#{session_id}", "sk": "quota"},
                UpdateExpression="SET remaining = remaining - :one",
                ConditionExpression="attribute_exists(pk) AND remaining > :zero",
                ExpressionAttributeValues={":one": 1, ":zero": 0},
                ReturnValues="UPDATED_NEW",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                raise QuotaExceeded(session_id) from exc
            raise
        return int(resp["Attributes"]["remaining"])

    def remaining(self, session_id: str) -> int | None:
        got = self._table.get_item(Key={"pk": f"session#{session_id}", "sk": "quota"})
        item = got.get("Item")
        return int(item["remaining"]) if item else None

    # -- global daily cap ------------------------------------------------------------

    def check_daily_cap(self) -> None:
        """Raise DailyCapExceeded when today's accumulated spend passed the cap.

        Called BEFORE the model is invoked (§13) — the check costs one DynamoDB read
        and no tokens.
        """
        got = self._table.get_item(Key={"pk": f"spend#{_today()}", "sk": "total"})
        spent = float(got.get("Item", {}).get("usd", 0))
        if spent >= self._settings.global_daily_spend_cap_usd:
            raise DailyCapExceeded(f"{spent:.2f} >= {self._settings.global_daily_spend_cap_usd}")

    def record_spend(self, usd: float) -> None:
        """Accumulate estimated request cost onto today's counter (atomic ADD)."""
        self._table.update_item(
            Key={"pk": f"spend#{_today()}", "sk": "total"},
            UpdateExpression="ADD usd :c SET expires_at = if_not_exists(expires_at, :ttl)",
            ExpressionAttributeValues={
                ":c": Decimal(str(round(usd, 6))),
                # Keep spend rows ~3 days for inspection, then TTL out.
                ":ttl": int(time.time()) + 3 * _DAY_SECONDS,
            },
        )


def make_quota_store(settings: Settings) -> QuotaStore | None:  # pragma: no cover - wiring
    if not settings.ddb_quota_table:
        return None
    import boto3

    table = boto3.resource("dynamodb", region_name=settings.aws_region).Table(
        settings.ddb_quota_table
    )
    return QuotaStore(table, settings)
