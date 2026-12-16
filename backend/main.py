import logging
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from db import crud
from db.db import get_session_factory
from routes.body_limit import BodySizeLimitMiddleware
from routes.router import router
from settings.settings import settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

# An analysis still pending or processing after this long was cut off by a restart.
STALE_ANALYSIS_AFTER = timedelta(minutes=15)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # The schema is created and updated by the migrations (alembic upgrade head), not here.
    try:
        with get_session_factory()() as session:
            failed = crud.fail_stale_analyses(session, STALE_ANALYSIS_AFTER)
        if failed:
            logger.info("Marked %s interrupted analyses as failed", failed)
    except Exception:
        logger.exception("Could not check for interrupted analyses at startup")
    yield


# The interactive docs are for development; production does not advertise the API.
docs = {} if not settings.is_production else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="Mine Yara my own financial bot", lifespan=lifespan, **docs)

if settings.cors_origins:
    # Only for a web build: the native app does not send an Origin and needs no CORS.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

# Room for the multipart framing around the file itself.
MULTIPART_OVERHEAD = 64 * 1024
app.add_middleware(
    BodySizeLimitMiddleware,
    default_max_bytes=settings.MAX_JSON_KB * 1024,
    max_bytes_by_path={"/api/statements": settings.MAX_STATEMENT_MB * 1024 * 1024 + MULTIPART_OVERHEAD},
)

app.include_router(router)


@app.get("/health")
def health():
    """Liveness: the process answers. Used by the platform's health check."""
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    """Readiness: the database answers too."""
    try:
        with get_session_factory()() as session:
            session.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Readiness check: the database is unreachable")
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database unavailable") from None
    return {"status": "ok"}
