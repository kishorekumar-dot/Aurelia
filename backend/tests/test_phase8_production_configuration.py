"""
Phase 8 Production Configuration & Security Acceptance Tests.

Verifies:
  - Task 1: Environment-specific validation, persistent DB enforcement, ephemeral defaults rejection.
  - Task 2: JWT secret strength, DEBUG mode rejection in prod, CORS localhost exclusion in production.
  - Task 3: Storage health probe & cleanup, path safety.
  - Task 4: Operational health probe status codes and data leakage protection.
  - Task 5: Production CORS origin allowlist isolation.
"""

import os
import pytest
from pathlib import Path
from pydantic import ValidationError

from app.core.config import Settings
from app.services.storage.storage_service import storage_service


def test_production_rejects_insecure_jwt_secret():
    """In production, weak, short, or default JWT secrets must be rejected at startup."""
    with pytest.raises(ValidationError) as exc:
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET="short-secret",
            DB_URL="postgresql://user:pass@localhost:5432/db",
        )
    assert "JWT_SECRET" in str(exc.value)


def test_production_rejects_default_jwt_secret():
    """In production, the default development secret marker must be rejected."""
    with pytest.raises(ValidationError) as exc:
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET="aurelia-dev-sec-4f8e21a9c3d7b5601249e0f63a8d1b5c7e92",
            DB_URL="postgresql://user:pass@localhost:5432/db",
        )
    assert "JWT_SECRET" in str(exc.value)


def test_production_accepts_strong_jwt_secret():
    """In production, a strong random 32+ character secret is accepted."""
    s = Settings(
        ENVIRONMENT="production",
        JWT_SECRET="c8f9a2b1d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f",
        DB_URL="postgresql://user:pass@localhost:5432/db",
    )
    assert s.JWT_SECRET.startswith("c8f9a2b1d4")


def test_production_rejects_debug_mode():
    """In production, DEBUG=True must raise a validation error."""
    with pytest.raises(ValidationError) as exc:
        Settings(
            ENVIRONMENT="production",
            DEBUG=True,
            JWT_SECRET="c8f9a2b1d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f",
            DB_URL="postgresql://user:pass@localhost:5432/db",
        )
    assert "DEBUG" in str(exc.value)


def test_production_rejects_ephemeral_db_without_explicit_opt_in():
    """In production, ephemeral /tmp databases cannot silently be used."""
    with pytest.raises(ValidationError) as exc:
        Settings(
            ENVIRONMENT="production",
            DB_URL="sqlite:////tmp/ephemeral.db",
            ALLOW_EPHEMERAL_STORAGE=False,
            JWT_SECRET="c8f9a2b1d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f",
        )
    assert "DB_URL" in str(exc.value)


def test_production_cors_excludes_localhost_by_default():
    """In production, localhost and loopback origins must be stripped from CORS allowlist."""
    s = Settings(
        ENVIRONMENT="production",
        JWT_SECRET="c8f9a2b1d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f",
        DB_URL="postgresql://user:pass@localhost:5432/db",
        CORS_EXTRA_ORIGINS="https://custom-frontend.vercel.app",
        ALLOW_LOCALHOST_IN_PRODUCTION=False,
    )
    origins = s.get_all_cors_origins()
    for o in origins:
        assert "localhost" not in o, f"localhost leaked in production CORS: {o}"
        assert "127.0.0.1" not in o, f"127.0.0.1 leaked in production CORS: {o}"
    assert "https://aurelia-d769.vercel.app" in origins
    assert "https://custom-frontend.vercel.app" in origins


def test_development_cors_retains_localhost():
    """In development, localhost origins must remain available."""
    s = Settings(
        ENVIRONMENT="development",
        JWT_SECRET="dev-secret",
    )
    origins = s.get_all_cors_origins()
    assert any("localhost:5173" in o for o in origins)
    assert any("127.0.0.1:5173" in o for o in origins)


def test_storage_service_cleanup_temp_files(tmp_path):
    """StorageService cleanup_temp_files correctly removes stale files and preserves fresh ones."""
    temp_dir = tmp_path / "temp_proc"
    temp_dir.mkdir()
    
    stale_file = temp_dir / "stale.tmp"
    stale_file.write_text("stale data")
    
    # Backdate mtime by 2 hours
    past_time = os.path.getmtime(stale_file) - 7200
    os.utime(stale_file, (past_time, past_time))
    
    fresh_file = temp_dir / "fresh.tmp"
    fresh_file.write_text("fresh data")
    
    # Temporarily override temp_dir on storage_service
    old_temp = storage_service.temp_dir
    try:
        storage_service.temp_dir = temp_dir
        cleaned = storage_service.cleanup_temp_files(max_age_seconds=3600)
        assert cleaned == 1
        assert not stale_file.exists()
        assert fresh_file.exists()
    finally:
        storage_service.temp_dir = old_temp


def test_production_allows_localhost_when_explicitly_configured():
    """In production, localhost origins are retained only if ALLOW_LOCALHOST_IN_PRODUCTION is True."""
    s = Settings(
        ENVIRONMENT="production",
        JWT_SECRET="c8f9a2b1d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f",
        DB_URL="postgresql://user:pass@localhost:5432/db",
        ALLOW_LOCALHOST_IN_PRODUCTION=True,
    )
    origins = s.get_all_cors_origins()
    assert any("localhost" in o for o in origins)


def test_production_allows_ephemeral_db_when_explicitly_configured():
    """In production, ephemeral /tmp database is accepted when ALLOW_EPHEMERAL_STORAGE is True."""
    s = Settings(
        ENVIRONMENT="production",
        JWT_SECRET="c8f9a2b1d4e5f60718293a4b5c6d7e8f90a1b2c3d4e5f60718293a4b5c6d7e8f",
        DB_URL="sqlite:////tmp/ephemeral_test.db",
        ALLOW_EPHEMERAL_STORAGE=True,
    )
    assert "ephemeral_test.db" in s.DB_URL


def test_health_endpoint_safe_response_no_secrets_leaked():
    """Health check response exposes operational availability without leaking credentials or paths."""
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    data = res.json()

    assert data.get("status") in ("healthy", "degraded")
    assert "database" in data
    assert "storage" in data

    # Verify no credentials, passwords, or secret strings are leaked
    body_str = res.text.lower()
    for sensitive_keyword in ["password", "secret", "token", "key", "authorization"]:
        assert sensitive_keyword not in body_str, f"Sensitive keyword {sensitive_keyword} in health response"


def test_storage_diagnostics_structure():
    """Storage diagnostics reports configuration without exposing secret values."""
    diag = storage_service.get_diagnostics()
    assert "backend_type" in diag
    assert "storage_dir_exists" in diag
    assert "upload_dir_writable" in diag
    assert "max_upload_size_mb" in diag
    assert "allowed_extensions" in diag
    assert diag["max_upload_size_mb"] == 25

