"""CloudWatch business metrics via EMF (CLAUDE.md §16).

Embedded Metric Format: a specially-shaped JSON log line that CloudWatch automatically
parses into metrics — no PutMetricData call, no extra IAM (the log permission already
exists), and the raw line stays queryable in Logs. One emission per answered request from
the chat completion hook, powering the dashboard's refusal rate, guardrail-block rate,
and estimated spend without a second data path.

No PII: only the path taken and the estimated cost — never question or answer text (§16).
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

logger = logging.getLogger("metrics")

NAMESPACE = "APRAQA"


def emit_request_metrics(
    *, environment: str, path: str, estimated_cost_usd: float, latency_ms: int
) -> None:
    """Emit one EMF record for a completed request.

    Metrics: RequestCount (1), EstimatedCostUSD, LatencyMs — all dimensioned by
    Environment. `Path` rides as a metadata field (queryable, not a metric dimension) so
    the cardinality of the metric stays bounded while refusal/block rates stay derivable
    via metric-math filters in the dashboard.
    """
    record: dict[str, Any] = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": NAMESPACE,
                    "Dimensions": [["Environment"], ["Environment", "Path"]],
                    "Metrics": [
                        {"Name": "RequestCount", "Unit": "Count"},
                        {"Name": "EstimatedCostUSD", "Unit": "None"},
                        {"Name": "LatencyMs", "Unit": "Milliseconds"},
                    ],
                }
            ],
        },
        "Environment": environment,
        "Path": path,
        "RequestCount": 1,
        "EstimatedCostUSD": round(estimated_cost_usd, 6),
        "LatencyMs": latency_ms,
    }
    # EMF must be the whole log message (no logger prefix), so print the JSON directly to
    # the same stdout the Lambda runtime ships to CloudWatch.
    print(json.dumps(record))  # noqa: T201 - EMF requires a bare JSON line
