import os
from decimal import Decimal

from dotenv import load_dotenv
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

load_dotenv()

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
DATABASE_URL = os.getenv("DATABASE_URL")

if not TEST_DATABASE_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL is not set. Refusing to run tests without a dedicated PostgreSQL test database."
    )

normalized_test_url = TEST_DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
normalized_prod_url = (
    DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
    if DATABASE_URL
    else None
)

if normalized_prod_url and normalized_test_url == normalized_prod_url:
    raise RuntimeError(
        "TEST_DATABASE_URL must NOT be equal to DATABASE_URL. Refusing to run tests against the main database."
    )

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import hash_password  # noqa: E402

TEST_PASSWORD = "TestPassword123!"
TEST_PASSWORD_HASH = hash_password(TEST_PASSWORD)  # computed once, reused by every test

TEST_ENGINE = create_engine(normalized_test_url, pool_pre_ping=True)
TestingSessionLocal = sessionmaker(bind=TEST_ENGINE, autoflush=False, autocommit=False)


@pytest.fixture(scope="session", autouse=True)
def setup_test_schema():
    """Create all tables once per test session on TEST_DATABASE_URL and drop them at the end."""
    Base.metadata.drop_all(bind=TEST_ENGINE)
    Base.metadata.create_all(bind=TEST_ENGINE)
    yield
    Base.metadata.drop_all(bind=TEST_ENGINE)
    TEST_ENGINE.dispose()


@pytest.fixture(autouse=True)
def clean_tables():
    """Truncate all tables between tests so every test starts with a clean database."""
    yield
    with TEST_ENGINE.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE requisition_events, line_items, requisitions, users "
                "RESTART IDENTITY CASCADE"
            )
        )


@pytest.fixture
def db_session():
    """Yield a SQLAlchemy session connected to the PostgreSQL test database."""
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client():
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def users(db_session):
    """Create standard requester and approver accounts for tests."""
    r1 = User(
        email="requester1@test.com",
        password_hash=TEST_PASSWORD_HASH,
        role="requester",
        approval_limit=None,
    )
    r2 = User(
        email="requester2@test.com",
        password_hash=TEST_PASSWORD_HASH,
        role="requester",
        approval_limit=None,
    )
    a_low = User(
        email="approver5k@test.com",
        password_hash=TEST_PASSWORD_HASH,
        role="approver",
        approval_limit=Decimal("5000.00"),
    )
    a_high = User(
        email="approver50k@test.com",
        password_hash=TEST_PASSWORD_HASH,
        role="approver",
        approval_limit=Decimal("50000.00"),
    )
    db_session.add_all([r1, r2, a_low, a_high])
    db_session.commit()
    for u in (r1, r2, a_low, a_high):
        db_session.refresh(u)

    return {
        "requester1": r1,
        "requester2": r2,
        "approver_5k": a_low,
        "approver_50k": a_high,
    }


@pytest.fixture
def login_headers(client):
    """Return a helper that logs in via /auth/login and returns Bearer auth headers."""

    def _login(email: str, password: str = TEST_PASSWORD) -> dict[str, str]:
        resp = client.post(
            "/auth/login",
            json={"email": email, "password": password},
        )
        assert resp.status_code == 200, f"Login failed for {email}: {resp.text}"
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _login
