"""FastAPI routes for ResearchPilot."""

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.research import ResearchHistory
from app.schemas import (
    HealthResponse,
    LLMStatus,
    ResearchRequest,
    ResearchResponse,
    ResearchSummary,
    WebSearchStatus,
)
from app.services.research_service import (
    create_research_record,
    list_research,
    run_research_job,
    serialize_research,
    serialize_summary,
)

APP_VERSION = "1.0.0"

router = APIRouter(prefix="/api", tags=["research"])


@router.get("/health", response_model=HealthResponse, summary="Health and configuration status")
def health() -> HealthResponse:
    """Report whether the API is running and which external services are configured.

    Always returns 200 while the API process is alive. Secret values are never included.
    """
    settings = get_settings()
    llm_ready = settings.llm_configured
    search_ready = settings.search_configured
    return HealthResponse(
        status="ok" if (llm_ready and search_ready) else "degraded",
        app="ResearchPilot API",
        version=APP_VERSION,
        llm=LLMStatus(
            model=settings.groq_model,
            configured=llm_ready,
            timeout_seconds=settings.groq_timeout_seconds,
        ),
        web_search=WebSearchStatus(
            configured=search_ready,
            max_results=settings.max_search_results,
        ),
        agent_operational=settings.agent_configured,
        max_agent_iterations=settings.max_agent_iterations,
    )


@router.post(
    "/research",
    response_model=ResearchResponse,
    status_code=201,
    summary="Run the research agent",
)
def create_research(
    payload: ResearchRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    wait: bool = Query(
        default=True,
        description=(
            "When true (default) the request waits for the agent to finish and returns the final result. "
            "When false the request returns 202 immediately and the agent runs in the background; "
            "poll GET /api/history/{id} for live execution events."
        ),
    ),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    record = create_research_record(db, payload.task)

    if wait:
        run_research_job(record.id)
        db.expire_all()
        refreshed = db.get(ResearchHistory, record.id)
        if refreshed is None:  # pragma: no cover - the record was just created
            raise HTTPException(status_code=500, detail="The research record could not be loaded.")
        response.status_code = 201
        return serialize_research(refreshed)

    background_tasks.add_task(run_research_job, record.id)
    response.status_code = 202
    return serialize_research(record)


@router.get("/history", response_model=list[ResearchSummary], summary="List saved research tasks")
def get_history(
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[ResearchSummary]:
    return [serialize_summary(record) for record in list_research(db, limit)]


@router.get("/history/{research_id}", response_model=ResearchResponse, summary="Get one research task")
def get_history_item(
    research_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> ResearchResponse:
    record = db.get(ResearchHistory, research_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Research entry not found.")
    return serialize_research(record)


@router.delete("/history/{research_id}", status_code=204, summary="Delete a research task")
def delete_history_item(
    research_id: int = Path(ge=1),
    db: Session = Depends(get_db),
) -> Response:
    record = db.get(ResearchHistory, research_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Research entry not found.")
    db.delete(record)
    db.commit()
    return Response(status_code=204)
