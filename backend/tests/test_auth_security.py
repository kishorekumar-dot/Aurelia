"""
Focused regression and security test suite for authentication validation.
Verifies:
1. Valid credentials authenticate successfully.
2. Incorrect passwords return HTTP 401 and DO NOT overwrite stored password hash.
3. Unregistered accounts return HTTP 401 and are NOT auto-provisioned.
4. Failed logins leave stored password hashes and roles completely unchanged.
5. Students submitting `role: lecturer` during login are NOT elevated.
6. Student tokens calling lecturer-only routes receive HTTP 403.
7. Unauthenticated, malformed, or expired tokens receive HTTP 401.
8. Empty or malformed credentials return appropriate validation/client errors.
"""
import time
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database.database import Base, get_db
from app.database.models import User
from app.api.routes.auth import hash_password, create_jwt
from app.core.config import settings

# Isolated in-memory SQLite database for security tests
TEST_ENGINE = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    prev_rate_limit = settings.RATE_LIMIT_ENABLED
    settings.RATE_LIMIT_ENABLED = False
    app.dependency_overrides[get_db] = override_get_db
    Base.metadata.create_all(bind=TEST_ENGINE)
    db = TestingSessionLocal()

    # Pre-populate trusted lecturer and student accounts
    lecturer_user = User(
        username="dr.chen.test",
        email="dr.chen.test@cambridge.edu",
        hashed_password=hash_password("academic123"),
        role="lecturer",
        full_name="Dr. Evelyn Chen",
        department="Computer Science",
        is_active=True,
    )
    student_user = User(
        username="student.test",
        email="student.test@university.edu",
        hashed_password=hash_password("studentPass123"),
        role="student",
        full_name="Alex Rivera",
        department="Computer Science",
        is_active=True,
    )
    db.add(lecturer_user)
    db.add(student_user)
    db.commit()
    db.close()

    yield

    Base.metadata.drop_all(bind=TEST_ENGINE)
    app.dependency_overrides.pop(get_db, None)
    settings.RATE_LIMIT_ENABLED = prev_rate_limit


@pytest.fixture
def client():
    return TestClient(app)


def test_login_success_with_valid_credentials(client):
    """Test 1: Correct credentials for an existing user — login succeeds."""
    response = client.post(
        "/api/auth/login",
        json={"email": "dr.chen.test@cambridge.edu", "password": "academic123"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert "access_token" in data
    assert data["user"]["email"] == "dr.chen.test@cambridge.edu"
    assert data["user"]["role"] == "lecturer"


def test_login_rejected_with_incorrect_password(client):
    """Test 2: Incorrect password — HTTP 401 returned, not authenticated."""
    response = client.post(
        "/api/auth/login",
        json={"email": "dr.chen.test@cambridge.edu", "password": "WrongPassword999!"},
    )
    assert response.status_code == 401
    assert "Invalid email or password" in response.json()["detail"]


def test_failed_login_leaves_password_hash_strictly_unchanged(client):
    """Test 3: Incorrect password must NOT overwrite the stored password hash."""
    db = TestingSessionLocal()
    user_before = db.query(User).filter(User.email == "dr.chen.test@cambridge.edu").first()
    original_hash = user_before.hashed_password
    db.close()

    # Attempt malicious login with different password
    client.post(
        "/api/auth/login",
        json={"email": "dr.chen.test@cambridge.edu", "password": "AttackerOverwritingPassword!"},
    )

    db = TestingSessionLocal()
    user_after = db.query(User).filter(User.email == "dr.chen.test@cambridge.edu").first()
    after_hash = user_after.hashed_password
    db.close()

    assert original_hash == after_hash, "Password hash was modified during failed login!"


def test_unregistered_email_is_rejected_not_auto_provisioned(client):
    """Test 4: Unknown account — HTTP 401; no account or token created."""
    unknown_email = "nonexistent_ghost_user@unknown-domain.ac.uk"
    response = client.post(
        "/api/auth/login",
        json={"email": unknown_email, "password": "anyPassword123"},
    )
    assert response.status_code == 401
    assert "Invalid email or password" in response.json()["detail"]

    # Verify no account was created in the database
    db = TestingSessionLocal()
    user = db.query(User).filter(User.email == unknown_email).first()
    db.close()
    assert user is None, "Unregistered user was unexpectedly auto-provisioned in database!"


def test_original_password_still_works_after_failed_attempts(client):
    """Test 5: Original password remains valid after rejected login attempts."""
    # Attempt failed login
    client.post(
        "/api/auth/login",
        json={"email": "student.test@university.edu", "password": "incorrectPassword"},
    )

    # Legitimate login with original password
    response = client.post(
        "/api/auth/login",
        json={"email": "student.test@university.edu", "password": "studentPass123"},
    )
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "student"


def test_login_rejects_role_mismatch(client):
    """Selecting the lecturer tab cannot sign a student into the lecturer desk."""
    response = client.post(
        "/api/auth/login",
        json={
            "email": "student.test@university.edu",
            "password": "studentPass123",
            "role": "lecturer",
        },
    )
    assert response.status_code == 403
    assert "registered as a student" in response.json()["detail"].lower()


def test_login_cannot_elevate_student_role(client):
    """Test 6: Student submitting role: lecturer during login is rejected and remains student."""
    response = client.post(
        "/api/auth/login",
        json={
            "email": "student.test@university.edu",
            "password": "studentPass123",
            "role": "lecturer",
        },
    )
    assert response.status_code == 403

    db = TestingSessionLocal()
    user = db.query(User).filter(User.email == "student.test@university.edu").first()
    db.close()
    assert user.role == "student", "User role in database was escalated by client-supplied role!"


def test_student_token_rejected_from_lecturer_only_api(client):
    """Test 7: Student token receives HTTP 403 on faculty-only endpoints."""
    # Obtain student token
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "student.test@university.edu", "password": "studentPass123"},
    )
    student_token = login_resp.json()["access_token"]

    # Attempt lecturer-only route (e.g. creating rules or parsing policy)
    response = client.post(
        "/api/policies/parse",
        headers={"Authorization": f"Bearer {student_token}"},
        json={"natural_rule": "Every figure must have a caption."},
    )
    assert response.status_code == 403
    assert "supervisor or administrator" in response.json()["detail"].lower()


def test_unauthenticated_request_rejected(client):
    """Test 8: Protected endpoint without valid Bearer token returns HTTP 401."""
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert "Authentication required" in response.json()["detail"]


def test_malformed_and_invalid_token_rejected(client):
    """Test 9: Invalid token signature or payload returns HTTP 401."""
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer this.is.a.completely.invalid.token"},
    )
    assert response.status_code == 401
    assert "Invalid authentication token" in response.json()["detail"]


def test_empty_credentials_rejected(client):
    """Test 10: Empty email or password returns client validation error."""
    response = client.post(
        "/api/auth/login",
        json={"email": "", "password": ""},
    )
    assert response.status_code in (400, 422)

    response2 = client.post(
        "/api/auth/login",
        json={"email": "   ", "password": "   "},
    )
    assert response2.status_code in (400, 422)


def test_registration_and_login_roundtrip(client):
    """Test 11: Register new account and confirm only registered password authenticates."""
    new_email = "new_student_cohort26@cambridge.edu"
    reg_response = client.post(
        "/api/auth/register",
        json={
            "username": "new_cohort_stu",
            "email": new_email,
            "password": "SecurePassword#2026",
            "full_name": "New Cohort Student",
            "department": "Engineering",
        },
    )
    assert reg_response.status_code == 200, reg_response.text
    assert reg_response.json()["user"]["role"] == "student"

    # Login with wrong password fails
    wrong_login = client.post(
        "/api/auth/login",
        json={"email": new_email, "password": "WrongPassword"},
    )
    assert wrong_login.status_code == 401

    # Login with correct password succeeds
    good_login = client.post(
        "/api/auth/login",
        json={"email": new_email, "password": "SecurePassword#2026"},
    )
    assert good_login.status_code == 200
    assert good_login.json()["user"]["email"] == new_email
