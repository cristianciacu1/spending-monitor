import uuid
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import InvalidTokenError, PyJWKClientError

from app.config import get_settings
from app.errors import ApiError

ALLOWED_JWT_ALGORITHMS = ["ES256", "ES384", "RS256", "RS384", "EdDSA"]
_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: uuid.UUID
    email: str
    full_name: str | None


@lru_cache
def get_jwks_client() -> PyJWKClient:
    settings = get_settings()
    return PyJWKClient(
        settings.jwks_url,
        cache_keys=True,
        lifespan=3600,
    )


def _extract_full_name(payload: dict[str, Any]) -> str | None:
    user_metadata = payload.get("user_metadata")
    if isinstance(user_metadata, dict):
        for key in ("full_name", "name"):
            value = user_metadata.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()

    raw_name = payload.get("name")
    if isinstance(raw_name, str) and raw_name.strip():
        return raw_name.strip()
    return None


def verify_supabase_token(token: str) -> AuthenticatedUser:
    settings = get_settings()
    jwks_client = get_jwks_client()

    try:
        signing_key = jwks_client.get_signing_key_from_jwt(token)
        payload: dict[str, Any] = jwt.decode(
            token,
            signing_key.key,
            algorithms=ALLOWED_JWT_ALGORITHMS,
            audience="authenticated",
            issuer=settings.jwt_issuer,
            options={"require": ["sub", "exp"]},
        )
    except (PyJWKClientError, InvalidTokenError) as exc:
        raise ApiError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Invalid or expired authentication token.",
        ) from exc

    sub = payload.get("sub")
    try:
        user_id = uuid.UUID(str(sub))
    except (TypeError, ValueError) as exc:
        raise ApiError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Authentication token contains an invalid subject.",
        ) from exc

    raw_email = payload.get("email")
    email = raw_email.strip() if isinstance(raw_email, str) else ""

    return AuthenticatedUser(
        user_id=user_id,
        email=email,
        full_name=_extract_full_name(payload),
    )


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise ApiError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Missing or invalid Bearer token.",
        )
    return verify_supabase_token(credentials.credentials.strip())
