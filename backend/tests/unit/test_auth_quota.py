"""Auth, quota, cap, and audit (§12, §13, §17).

JWT verification runs against a REAL RS256 keypair with the JWKS client monkeypatched —
signature, issuer, client and token_use checks all execute for real. Quota/cap/audit run
over moto DynamoDB. The decisive safety test: when the daily cap is reached, /api/chat
returns 429 BEFORE the model (or graph) is invoked.
"""

from __future__ import annotations

import time
from typing import Any

import boto3
import jwt as pyjwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from moto import mock_aws

from app.api.main import create_app
from app.core import auth as auth_mod
from app.core.audit import AuditStore
from app.core.config import Settings
from app.core.quota import QuotaExceeded, QuotaStore, estimate_cost_usd
from app.models.retrieval import RetrievedChunk

REGION = "ap-southeast-2"


# --- helpers ------------------------------------------------------------------------


def _settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, pinecone_api_key="x", **overrides)


@pytest.fixture()
def table() -> Any:
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name=REGION)
        resource.create_table(
            TableName="test-quota",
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
        yield resource.Table("test-quota")


_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _FakeSigningKey:
    key = _KEY.public_key()


class _FakeJWKSClient:
    def get_signing_key_from_jwt(self, token: str) -> _FakeSigningKey:
        return _FakeSigningKey()


def _auth_settings() -> Settings:
    return _settings(cognito_user_pool_id="ap-southeast-2_TEST", cognito_client_id="client123")


def _token(settings: Settings, **claim_overrides: Any) -> str:
    claims = {
        "iss": auth_mod.issuer(settings),
        "client_id": settings.cognito_client_id,
        "token_use": "access",
        "exp": int(time.time()) + 3600,
        **claim_overrides,
    }
    return pyjwt.encode({k: v for k, v in claims.items() if v is not None}, _KEY, algorithm="RS256")


@pytest.fixture(autouse=True)
def _patch_jwks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth_mod, "_jwks_client", lambda url: _FakeJWKSClient())


# --- auth ---------------------------------------------------------------------------


def test_valid_access_token_verifies() -> None:
    settings = _auth_settings()
    claims = auth_mod.verify_token(_token(settings), settings)
    assert claims["client_id"] == "client123"


@pytest.mark.parametrize(
    "override",
    [
        {"exp": int(time.time()) - 10},  # expired
        {"iss": "https://cognito-idp.ap-southeast-2.amazonaws.com/OTHER_POOL"},  # wrong pool
        {"client_id": "someone-else"},  # wrong app client
        {"token_use": "id"},  # id token where an access token is required
    ],
)
def test_bad_tokens_rejected(override: dict[str, Any]) -> None:
    settings = _auth_settings()
    with pytest.raises(auth_mod.AuthError):
        auth_mod.verify_token(_token(settings, **override), settings)


# --- quota mechanics ----------------------------------------------------------------


def test_session_quota_decrements_and_exhausts(table: Any) -> None:
    store = QuotaStore(table, _settings(session_question_quota=2))
    session = store.create_session()
    assert session.remaining == 2
    assert store.consume_question(session.session_id) == 1
    assert store.consume_question(session.session_id) == 0
    with pytest.raises(QuotaExceeded):
        store.consume_question(session.session_id)


def test_unknown_session_gets_no_free_quota(table: Any) -> None:
    store = QuotaStore(table, _settings())
    with pytest.raises(QuotaExceeded):
        store.consume_question("invented-session-id")


def test_daily_cap_accumulates_and_trips(table: Any) -> None:
    from app.core.quota import DailyCapExceeded

    store = QuotaStore(table, _settings(global_daily_spend_cap_usd=0.01))
    store.check_daily_cap()  # nothing spent yet — passes
    store.record_spend(0.005)
    store.check_daily_cap()  # under cap — passes
    store.record_spend(0.006)
    with pytest.raises(DailyCapExceeded):
        store.check_daily_cap()


def test_cost_estimate_is_conservative() -> None:
    settings = _settings()
    cost = estimate_cost_usd("q" * 4000, "a" * 4000, settings)
    assert cost == pytest.approx((2000 / 1000) * settings.cost_per_1k_tokens_usd)


# --- API enforcement chain ----------------------------------------------------------


class _ExplodingGraph:
    """The cap test's tripwire: ANY use of the graph means model spend was risked."""

    def __init__(self) -> None:
        self.invoked = False

    def stream(self, *a: Any, **k: Any) -> Any:
        self.invoked = True
        raise AssertionError("graph must not run when capped")

    def get_state(self, *a: Any, **k: Any) -> Any:
        self.invoked = True
        raise AssertionError("graph must not run when capped")


def _client(table: Any, settings: Settings, graph: Any = None) -> TestClient:
    store = QuotaStore(table, settings)
    app = create_app(
        settings,
        graph=graph or _ExplodingGraph(),
        deps=None,
        quota_store=store,
        audit_store=None,
    )
    return TestClient(app)


def test_chat_unauthenticated_is_401(table: Any) -> None:
    client = _client(table, _auth_settings())
    resp = client.post("/api/chat", json={"message": "hi", "thread_id": "t"})
    assert resp.status_code == 401
    resp = client.post(
        "/api/chat", json={"message": "hi"}, headers={"authorization": "Bearer garbage"}
    )
    assert resp.status_code == 401


def test_daily_cap_blocks_before_model_invocation(table: Any) -> None:
    # THE §13 test: cap reached → clear message, zero graph/model activity.
    settings = _auth_settings()
    settings.global_daily_spend_cap_usd = 0.001
    graph = _ExplodingGraph()
    client = _client(table, settings, graph=graph)
    QuotaStore(table, settings).record_spend(0.002)

    token = _token(settings)
    session = client.post("/api/session")
    assert session.status_code == 429  # even session creation reports the cap

    resp = client.post(
        "/api/chat",
        json={"message": "hi"},
        headers={"authorization": f"Bearer {token}", "x-session-id": "s1"},
    )
    assert resp.status_code == 429
    assert resp.json()["error"] == "demo_limit_reached"
    assert "resets tomorrow" in resp.json()["message"]
    assert graph.invoked is False  # nothing reached the model


def test_quota_exhausted_is_explicit_never_silent(table: Any) -> None:
    settings = _auth_settings()
    settings.session_question_quota = 1
    client = _client(table, settings)
    store_session = client.post("/api/session")
    # auth enabled but no Cognito configured -> 503 guard; use store directly instead
    assert store_session.status_code == 503

    store = QuotaStore(table, settings)
    session = store.create_session()
    token = _token(settings)
    # x-auth-token path: through CloudFront OAC the Authorization header is replaced by
    # the OAC SigV4 signature, so the deployed client uses this header.
    headers = {"x-auth-token": token, "x-session-id": session.session_id}

    # One question allowed (graph explodes, but AFTER quota consumption — acceptable in
    # this test: we only assert the quota path, via the second request's 429).
    with pytest.raises(AssertionError):
        client.post("/api/chat", json={"message": "q1"}, headers=headers)
    resp = client.post("/api/chat", json={"message": "q2"}, headers=headers)
    assert resp.status_code == 429
    assert resp.json()["error"] == "quota_exhausted"
    assert "50-question" in resp.json()["message"] or "quota" in resp.json()["message"]


def test_session_endpoint_without_auth_configured_returns_session(table: Any) -> None:
    # Local-dev shape: no Cognito → token empty, session + quota still real.
    settings = _settings(session_question_quota=50)
    client = _client(table, settings)
    resp = client.post("/api/session")
    assert resp.status_code == 200
    body = resp.json()
    assert body["token"] == ""
    assert body["quota_remaining"] == 50
    assert len(body["session_id"]) == 32


# --- audit --------------------------------------------------------------------------


def test_audit_record_written_with_ttl(table: Any) -> None:
    settings = _settings(audit_retention_days=1)
    store = AuditStore(table, settings)
    store.record(
        session_id="s1",
        correlation_id="c1",
        question="what is APS 110?",
        final_state={
            "answer": "APS 110 is...",
            "path": "answered",
            "retrieved": [
                RetrievedChunk(
                    id="F1#0",
                    score=0.7,
                    doc_id="F1",
                    chunk_index=0,
                    text="t",
                    standard_id="APS 110",
                )
            ],
            "grounding_score": 0.93,
        },
        latency_ms=1234,
    )
    items = table.scan()["Items"]
    assert len(items) == 1
    item = items[0]
    assert item["question"] == "what is APS 110?"
    assert item["chunk_ids"] == ["F1#0"]
    assert item["path"] == "answered"
    assert "expires_at" in item
