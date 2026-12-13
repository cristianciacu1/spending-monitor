import datetime as dt
import types
import uuid
from decimal import Decimal

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import auth
from app.auth import AuthenticatedUser, get_current_user, verify_supabase_token
from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.main import create_app
from app.models import Category, MonthlyBudget, UserProfile


def test_health_endpoint_is_unauthenticated(unauthenticated_client: TestClient) -> None:
    response = unauthenticated_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_swagger_docs_and_openapi_load(unauthenticated_client: TestClient) -> None:
    docs_response = unauthenticated_client.get("/docs")
    assert docs_response.status_code == 200

    openapi_response = unauthenticated_client.get("/openapi.json")
    assert openapi_response.status_code == 200
    paths = openapi_response.json()["paths"]
    assert "/health" in paths
    assert "/api/profile" in paths


def test_cors_allows_configured_frontend_origin(unauthenticated_client: TestClient) -> None:
    response = unauthenticated_client.options(
        "/api/profile",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Authorization,Content-Type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "authorization" in response.headers["access-control-allow-headers"].lower()


def test_unauthenticated_profile_returns_401_error_envelope(
    unauthenticated_client: TestClient,
) -> None:
    response = unauthenticated_client.get("/api/profile")
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert isinstance(body["error"]["message"], str)


def test_malformed_authorization_header_returns_401(
    unauthenticated_client: TestClient,
) -> None:
    response = unauthenticated_client.get(
        "/api/profile",
        headers={"Authorization": "Basic dXNlcjpwYXNz"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_not_found_uses_standard_error_envelope(unauthenticated_client: TestClient) -> None:
    response = unauthenticated_client.get("/api/nonexistent")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_verify_supabase_token_accepts_valid_es256_jwt(monkeypatch: pytest.MonkeyPatch) -> None:
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()

    settings = get_settings()
    user_id = uuid.uuid4()
    now = dt.datetime.now(dt.UTC)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": settings.jwt_issuer,
            "email": "jordan.meyer@example.com",
            "user_metadata": {"full_name": "Jordan Meyer"},
            "iat": int(now.timestamp()),
            "exp": int((now + dt.timedelta(minutes=5)).timestamp()),
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "test-kid"},
    )

    fake_client = types.SimpleNamespace(
        get_signing_key_from_jwt=lambda _tok: types.SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(auth, "get_jwks_client", lambda: fake_client)

    verified = verify_supabase_token(token)
    assert verified.user_id == user_id
    assert verified.email == "jordan.meyer@example.com"
    assert verified.full_name == "Jordan Meyer"


def test_verify_supabase_token_rejects_expired_and_wrong_audience(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_key = private_key.public_key()
    settings = get_settings()
    now = dt.datetime.now(dt.UTC)

    fake_client = types.SimpleNamespace(
        get_signing_key_from_jwt=lambda _tok: types.SimpleNamespace(key=public_key)
    )
    monkeypatch.setattr(auth, "get_jwks_client", lambda: fake_client)

    expired_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "aud": "authenticated",
            "iss": settings.jwt_issuer,
            "exp": int((now - dt.timedelta(minutes=5)).timestamp()),
        },
        private_key,
        algorithm="ES256",
    )
    with pytest.raises(ApiError) as expired_exc:
        verify_supabase_token(expired_token)
    assert expired_exc.value.status_code == 401

    wrong_aud_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "aud": "anon",
            "iss": settings.jwt_issuer,
            "exp": int((now + dt.timedelta(minutes=5)).timestamp()),
        },
        private_key,
        algorithm="ES256",
    )
    with pytest.raises(ApiError) as aud_exc:
        verify_supabase_token(wrong_aud_token)
    assert aud_exc.value.status_code == 401


def test_get_profile_auto_provisions_on_first_login(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    assert db_session.get(UserProfile, test_user.user_id) is None

    response = authenticated_client.get("/api/profile")
    assert response.status_code == 200
    assert response.json() == {
        "account": {
            "id": str(test_user.user_id),
            "name": "Jordan Meyer",
            "firstName": "Jordan",
            "initials": "JM",
            "email": "jordan.meyer@example.com",
        },
        "financialProfile": {
            "currency": "EUR",
            "defaultMonthlyTarget": 1500.0,
            "advisorTone": "Direct",
            "locationContext": "",
        },
    }

    stored = db_session.get(UserProfile, test_user.user_id)
    assert stored is not None
    assert stored.default_monthly_target == Decimal("1500.00")


def test_get_profile_derives_name_and_initials_from_email_when_missing(
    db_session: Session,
) -> None:
    app = create_app()
    user = AuthenticatedUser(
        user_id=uuid.uuid4(),
        email="ada.lovelace@example.com",
        full_name=None,
    )
    app.dependency_overrides[get_db] = lambda: (yield db_session)
    app.dependency_overrides[get_current_user] = lambda: user

    with TestClient(app) as client:
        response = client.get("/api/profile")

    assert response.status_code == 200
    account = response.json()["account"]
    assert account["name"] == "Ada Lovelace"
    assert account["firstName"] == "Ada"
    assert account["initials"] == "AL"


def test_patch_profile_updates_fields_and_upserts_month_budget(
    authenticated_client: TestClient,
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    # Auto-provision profile first
    assert authenticated_client.get("/api/profile").status_code == 200

    # Add an earlier historical month budget to ensure it is untouched
    db_session.add(
        MonthlyBudget(
            user_id=test_user.user_id,
            month="2026-11",
            target=Decimal("1400.00"),
        )
    )
    db_session.commit()

    response = authenticated_client.patch(
        "/api/profile",
        json={
            "defaultMonthlyTarget": 1600.555,
            "advisorTone": "Analytical",
            "locationContext": "  Berlin, DE  ",
            "applyTargetToMonth": "2026-12",
        },
    )
    assert response.status_code == 200
    assert response.json()["financialProfile"] == {
        "currency": "EUR",
        "defaultMonthlyTarget": 1600.56,
        "advisorTone": "Analytical",
        "locationContext": "Berlin, DE",
    }

    dec_budget = db_session.scalar(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == test_user.user_id,
            MonthlyBudget.month == "2026-12",
        )
    )
    nov_budget = db_session.scalar(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == test_user.user_id,
            MonthlyBudget.month == "2026-11",
        )
    )
    assert dec_budget is not None
    assert dec_budget.target == Decimal("1600.56")
    assert nov_budget is not None
    assert nov_budget.target == Decimal("1400.00")

    # Partial update modifies only the requested field and updates existing 2026-12 budget
    second_response = authenticated_client.patch(
        "/api/profile",
        json={
            "defaultMonthlyTarget": 1750.0,
            "applyTargetToMonth": "2026-12",
        },
    )
    assert second_response.status_code == 200
    assert second_response.json()["financialProfile"] == {
        "currency": "EUR",
        "defaultMonthlyTarget": 1750.0,
        "advisorTone": "Analytical",
        "locationContext": "Berlin, DE",
    }

    db_session.expire_all()
    dec_budget_updated = db_session.scalar(
        select(MonthlyBudget).where(
            MonthlyBudget.user_id == test_user.user_id,
            MonthlyBudget.month == "2026-12",
        )
    )
    assert dec_budget_updated is not None
    assert dec_budget_updated.target == Decimal("1750.00")


def test_patch_profile_validation_errors(authenticated_client: TestClient) -> None:
    bad_month = authenticated_client.patch(
        "/api/profile",
        json={"defaultMonthlyTarget": 1500, "applyTargetToMonth": "2026-13"},
    )
    assert bad_month.status_code == 400
    assert bad_month.json() == {
        "error": {
            "code": "INVALID_MONTH",
            "message": "Month must be in YYYY-MM format.",
        }
    }

    negative_target = authenticated_client.patch(
        "/api/profile",
        json={"defaultMonthlyTarget": 0},
    )
    assert negative_target.status_code == 422
    assert negative_target.json()["error"]["code"] == "VALIDATION_ERROR"

    invalid_tone = authenticated_client.patch(
        "/api/profile",
        json={"advisorTone": "Snarky"},
    )
    assert invalid_tone.status_code == 422
    assert invalid_tone.json()["error"]["code"] == "VALIDATION_ERROR"


def test_custom_category_unique_index_is_case_insensitive_per_user(
    db_session: Session,
    test_user: AuthenticatedUser,
) -> None:
    db_session.add(
        UserProfile(
            user_id=test_user.user_id,
            email=test_user.email,
            name="Jordan Meyer",
            first_name="Jordan",
            initials="JM",
        )
    )
    db_session.commit()

    db_session.add(
        Category(
            id="pet-care-1",
            user_id=test_user.user_id,
            name="Pet Care",
            short_name="Pet Care",
            color="#8c5e73",
            is_custom=True,
        )
    )
    db_session.commit()

    db_session.add(
        Category(
            id="pet-care-2",
            user_id=test_user.user_id,
            name="pet care",
            short_name="pet care",
            color="#5b6f4b",
            is_custom=True,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
