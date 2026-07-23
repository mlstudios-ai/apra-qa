"""Cognito JWT verification (CLAUDE.md §12) — full verification, not a stub.

Every /api/chat request carries a Bearer access token issued by our user pool via the
server-side session exchange. Verification is local: RS256 signature against the pool's
JWKS (fetched once per container and cached), plus issuer / client / token_use / expiry
claims. When no user pool is configured (local dev, unit tests), auth is DISABLED and
requests pass — deployed environments always configure the pool via Terraform.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

import jwt as pyjwt

from app.core.config import Settings

logger = logging.getLogger(__name__)


class AuthError(Exception):
    """Verification failed — the API layer maps this to 401."""


def auth_enabled(settings: Settings) -> bool:
    return bool(settings.cognito_user_pool_id and settings.cognito_client_id)


def issuer(settings: Settings) -> str:
    region = settings.aws_region
    return f"https://cognito-idp.{region}.amazonaws.com/{settings.cognito_user_pool_id}"


@lru_cache(maxsize=4)
def _jwks_client(jwks_url: str) -> pyjwt.PyJWKClient:  # pragma: no cover - cache wiring
    # Per-container cache: one JWKS fetch per cold start, not per request.
    return pyjwt.PyJWKClient(jwks_url, cache_keys=True)


def verify_token(token: str, settings: Settings) -> dict[str, Any]:
    """Return the verified claims, or raise AuthError.

    Cognito ACCESS tokens carry the app client in `client_id` (not `aud`) and
    `token_use=access` — both are checked explicitly.
    """
    jwks_url = f"{issuer(settings)}/.well-known/jwks.json"
    try:
        signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token)
        claims: dict[str, Any] = pyjwt.decode(
            token,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer(settings),
            options={"require": ["exp", "iss", "token_use", "client_id"]},
        )
    except pyjwt.PyJWTError as exc:
        raise AuthError(f"token verification failed: {type(exc).__name__}") from exc

    if claims.get("token_use") != "access":
        raise AuthError("wrong token_use")
    if claims.get("client_id") != settings.cognito_client_id:
        raise AuthError("token issued for a different client")
    return claims
