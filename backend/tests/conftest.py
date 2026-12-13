import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import AuthenticatedUser, get_current_user
from app.constants import PREDEFINED_CATEGORIES
from app.db import Base, get_db
from app.main import create_app
from app.models import Category


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    session = TestingSessionLocal()
    try:
        for spec in PREDEFINED_CATEGORIES:
            session.add(
                Category(
                    id=spec["id"],
                    user_id=None,
                    name=spec["name"],
                    short_name=spec["short_name"],
                    color=spec["color"],
                    is_custom=spec["is_custom"],
                )
            )
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def test_user() -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        email="jordan.meyer@example.com",
        full_name="Jordan Meyer",
    )


@pytest.fixture()
def second_user() -> AuthenticatedUser:
    return AuthenticatedUser(
        user_id=uuid.UUID("22222222-2222-4222-8222-222222222222"),
        email="alex.miller@example.com",
        full_name="Alex Miller",
    )


@pytest.fixture()
def unauthenticated_client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def authenticated_client(
    db_session: Session,
    test_user: AuthenticatedUser,
) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_get_current_user() -> AuthenticatedUser:
        return test_user

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user
    with TestClient(app) as client:
        yield client


@pytest.fixture()
def second_authenticated_client(
    db_session: Session,
    second_user: AuthenticatedUser,
) -> Generator[TestClient, None, None]:
    app = create_app()

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def _override_get_current_user() -> AuthenticatedUser:
        return second_user

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = _override_get_current_user
    with TestClient(app) as client:
        yield client
