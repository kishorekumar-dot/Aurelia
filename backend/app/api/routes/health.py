import logging
from typing import Dict, Any
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.core.config import settings

logger = logging.getLogger("aurelia.health")
router = APIRouter()


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    """
    Operational health probe (PRD §19, Phase 7 Task 5).
    Distinguishes application availability from critical dependency failures.
    """
    health_status: Dict[str, Any] = {
        "status": "healthy",
        "app": "operational",
        "environment": settings.ENVIRONMENT,
        "database": "unknown",
        "storage": "unknown",
    }
    is_healthy = True

    # 1. Critical Dependency: Database Connectivity
    try:
        db.execute(text("SELECT 1;"))
        health_status["database"] = "connected"
    except Exception as exc:
        logger.error("Health check failed on database probe: %s", exc)
        health_status["database"] = "disconnected"
        is_healthy = False

    # 2. Critical Dependency: Persistent Storage Accessibility (Local or Supabase)
    try:
        from app.services.storage.storage_service import storage_service
        if settings.STORAGE_BACKEND == "supabase" and storage_service.supabase.is_configured():
            if storage_service.supabase.check_health():
                health_status["storage"] = "accessible (supabase)"
            else:
                health_status["storage"] = "cloud_unreachable"
                is_healthy = False
        else:
            storage_dir = settings.UPLOAD_DIR
            storage_dir.mkdir(parents=True, exist_ok=True)
            probe_file = storage_dir / ".health_probe"
            probe_file.write_text("ok")
            probe_file.unlink()
            health_status["storage"] = "accessible (local)"
    except Exception as exc:
        logger.error("Health check failed on storage probe: %s", exc)
        health_status["storage"] = "inaccessible"
        is_healthy = False


    # 3. Optional Diagnostics
    health_status["ocr_enabled"] = settings.STORAGE_BACKEND != "disabled"

    if not is_healthy:
        health_status["status"] = "degraded"
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=health_status,
        )

    return health_status

