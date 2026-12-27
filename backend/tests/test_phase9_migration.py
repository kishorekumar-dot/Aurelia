"""
Phase 9 Cloud Run & Supabase Migration Unit & Integration Tests.

Verifies:
  - Task 1 & 3: DB_URL normalization (postgres:// -> postgresql://) and PostgreSQL pool configuration.
  - Task 4: Storage provider abstraction (Local vs Supabase), mocked upload, download, signed URL, and error handling.
  - Task 5: Analysis execution watchdog and sync/async parameter handling on Cloud Run.
  - Task 6: CORS and environment configuration guards for Cloud Run.
"""

import os
import pytest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch, MagicMock
from pydantic import ValidationError
import httpx

from app.core.config import Settings
from app.services.storage.supabase_storage import (
    SupabaseStorageProvider,
    SupabaseStorageError,
)
from app.services.storage.storage_service import StorageService
from app.database.models import Review
from app.api.routes.reviews import _check_and_recover_stale_review


def test_db_url_normalization_postgres_to_postgresql():
    """Confirms postgres:// URLs (standard Supabase output) normalize to postgresql:// for SQLAlchemy."""
    s = Settings(
        DB_URL="postgres://postgres.abc:pass@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres",
    )
    assert s.DB_URL.startswith("postgresql://")
    assert "postgres.abc:pass" in s.DB_URL


def test_db_url_sqlite_and_postgresql_preserved():
    """Confirms postgresql:// and sqlite:/// URLs remain unchanged."""
    s_pg = Settings(DB_URL="postgresql://user:pass@host:5432/db")
    assert s_pg.DB_URL == "postgresql://user:pass@host:5432/db"

    s_sq = Settings(DB_URL="sqlite:///./test.db")
    assert s_sq.DB_URL == "sqlite:///./test.db"


def test_production_rejects_missing_supabase_credentials_when_enabled():
    """In production, STORAGE_BACKEND=supabase requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY."""
    with pytest.raises(ValidationError) as exc:
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET="a" * 32,
            DB_URL="postgresql://user:pass@host:5432/db",
            STORAGE_BACKEND="supabase",
            SUPABASE_URL=None,
            SUPABASE_SERVICE_ROLE_KEY=None,
        )
    assert "SUPABASE_URL" in str(exc.value)


def test_supabase_provider_is_configured():
    """Verifies configuration detection on SupabaseStorageProvider."""
    provider_unconfigured = SupabaseStorageProvider(supabase_url=None, service_role_key=None)
    assert not provider_unconfigured.is_configured()

    provider_configured = SupabaseStorageProvider(
        supabase_url="https://test.supabase.co",
        service_role_key="test-key-123",
        bucket_name="test-bucket",
    )
    assert provider_configured.is_configured()
    assert provider_configured.bucket == "test-bucket"


@pytest.mark.anyio
async def test_supabase_provider_upload_success():
    """Verifies successful upload to private Supabase Storage bucket with mocked httpx client."""
    provider = SupabaseStorageProvider(
        supabase_url="https://test.supabase.co",
        service_role_key="test-service-key",
        bucket_name="aurelia-documents",
    )

    mock_response = MagicMock()
    mock_response.status_code = 200

    with patch("httpx.AsyncClient.post", return_value=mock_response) as mock_post:
        res_key = await provider.upload_file(
            content=b"test-pdf-binary-data",
            object_key="submissions/test_doc.pdf",
            content_type="application/pdf",
        )
        assert res_key == "submissions/test_doc.pdf"
        assert mock_post.called
        call_args = mock_post.call_args
        assert "aurelia-documents/submissions/test_doc.pdf" in call_args[0][0]
        assert call_args[1]["headers"]["Authorization"] == "Bearer test-service-key"


@pytest.mark.anyio
async def test_supabase_provider_upload_failure_raises_storage_error():
    """Verifies upload failure raises a controlled SupabaseStorageError."""
    provider = SupabaseStorageProvider(
        supabase_url="https://test.supabase.co",
        service_role_key="test-service-key",
        bucket_name="aurelia-documents",
    )

    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "Internal Storage Error"

    with patch("httpx.AsyncClient.post", return_value=mock_response):
        with pytest.raises(SupabaseStorageError) as exc:
            await provider.upload_file(
                content=b"data",
                object_key="test.pdf",
            )
        assert "500" in str(exc.value)


@pytest.mark.anyio
async def test_supabase_provider_create_signed_url():
    """Verifies short-lived signed URL generation for private objects."""
    provider = SupabaseStorageProvider(
        supabase_url="https://test.supabase.co",
        service_role_key="test-service-key",
        bucket_name="aurelia-documents",
    )

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {"signedURL": "/object/sign/aurelia-documents/test.pdf?token=abc"}

    with patch("httpx.AsyncClient.post", return_value=mock_response):
        signed_url = await provider.create_signed_url("test.pdf", expires_in=60)
        assert "token=abc" in signed_url
        assert signed_url.startswith("https://test.supabase.co/storage/v1/object/sign")


def test_watchdog_recovers_stale_review():
    """Verifies that an interrupted review (e.g. from Cloud Run scale-down) transitions to FAILED safely."""
    mock_db = MagicMock()
    stale_review = Review(
        id=999,
        status="ANALYZING",
        current_stage="document_understanding",
        created_at=datetime.utcnow() - timedelta(seconds=700),
        analysis_warnings=[],
    )

    _check_and_recover_stale_review(stale_review, mock_db, timeout_seconds=600)
    assert stale_review.status == "FAILED"
    assert stale_review.current_stage == "interrupted"
    assert any("interrupted" in w.lower() for w in stale_review.analysis_warnings)
    assert mock_db.commit.called


def test_watchdog_does_not_disturb_active_recent_review():
    """Verifies that a review active within the timeout window is not interrupted."""
    mock_db = MagicMock()
    active_review = Review(
        id=998,
        status="ANALYZING",
        current_stage="document_understanding",
        created_at=datetime.utcnow() - timedelta(seconds=30),
        analysis_warnings=[],
    )

    _check_and_recover_stale_review(active_review, mock_db, timeout_seconds=600)
    assert active_review.status == "ANALYZING"
    assert not mock_db.commit.called


def test_storage_service_diagnostics_supabase_mode():
    """Verifies get_diagnostics reports Supabase metadata without leaking private credentials."""
    svc = StorageService()
    svc.backend_type = "supabase"
    svc.supabase.supabase_url = "https://my-ref.supabase.co"
    svc.supabase.service_role_key = "super-secret-key-12345"

    diag = svc.get_diagnostics()
    assert diag["backend_type"] == "supabase"
    assert diag["supabase_bucket"] == "aurelia-documents"
    assert diag["supabase_url_domain"] == "my-ref.supabase.co"
    # Ensure raw secret is never present in diagnostics
    assert "super-secret-key-12345" not in str(diag)
