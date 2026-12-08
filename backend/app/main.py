from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1 import (
    agents,
    assistant,
    auth,
    departments,
    documents,
    evaluation,
    intelligence,
    okf,
    retrieval,
    search,
    users,
)
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging import configure_logging

settings = get_settings()
configure_logging("DEBUG" if settings.DEBUG else "INFO")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure storage directories exist
    _ = settings.upload_dir
    _ = settings.reports_dir
    yield


app = FastAPI(
    title="KOGNIVARA API",
    description=(
        "KOGNIVARA — Permission-Aware, Evidence-Grounded Organizational Knowledge "
        "Intelligence Framework Using Hybrid RAG and Knowledge Graphs."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    db_status = "ok"
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"
    return {
        "status": "healthy" if db_status == "ok" else "degraded",
        "service": settings.APP_NAME,
        "database": db_status,
        "llm_provider": settings.LLM_PROVIDER,
    }


api_prefix = settings.API_V1_PREFIX
app.include_router(auth.router, prefix=api_prefix)
app.include_router(users.router, prefix=api_prefix)
app.include_router(departments.router, prefix=api_prefix)
app.include_router(documents.router, prefix=api_prefix)
app.include_router(assistant.router, prefix=api_prefix)
app.include_router(search.router, prefix=api_prefix)
app.include_router(intelligence.router, prefix=api_prefix)
app.include_router(okf.router, prefix=api_prefix)
app.include_router(retrieval.router, prefix=api_prefix)
app.include_router(agents.router, prefix=api_prefix)
app.include_router(evaluation.router, prefix=api_prefix)
app.include_router(okf.router, prefix=api_prefix)
