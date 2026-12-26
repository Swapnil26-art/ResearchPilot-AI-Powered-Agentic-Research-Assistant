"""ResearchPilot FastAPI application entry point.

Run from the backend directory:
    uvicorn app.main:app --reload --port 8000
"""

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import APP_VERSION, router
from app.config import get_settings
from app.database import init_db
from app.utils.logging import get_logger, setup_logging

setup_logging(get_settings().log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_application: FastAPI):
    init_db()
    settings = get_settings()
    logger.info(
        "ResearchPilot API started (model=%s, llm_configured=%s, web_search_configured=%s, max_iterations=%s)",
        settings.groq_model,
        settings.llm_configured,
        settings.search_configured,
        settings.max_agent_iterations,
    )
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="ResearchPilot API",
        version=APP_VERSION,
        description=(
            "Agentic AI research assistant. An LLM decides which tools (web search, calculator, "
            "text analyzer) to use, observes the results and produces a sourced final report."
        ),
        lifespan=lifespan,
    )

    @application.middleware("http")
    async def limit_request_size(request: Request, call_next: Any):
        """Reject requests whose declared body exceeds the configured limit."""
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                size = int(content_length)
            except ValueError:
                size = 0
            if size > settings.max_request_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body is too large. The limit is {settings.max_request_bytes} bytes."},
                )
        return await call_next(request)

    # Added last so CORS headers are applied even to early middleware responses.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # Log the details server-side; never expose stack traces to clients.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "An unexpected server error occurred."})

    application.include_router(router)

    @application.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"name": "ResearchPilot API", "version": APP_VERSION, "docs": "/docs", "health": "/api/health"}

    return application


app = create_app()
