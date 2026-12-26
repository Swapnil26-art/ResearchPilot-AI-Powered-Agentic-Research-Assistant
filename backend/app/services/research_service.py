"""Research persistence and background execution service."""

import time
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.research_agent import run_research_agent
from app.config import get_settings
from app.database import SessionLocal
from app.models.research import ResearchHistory
from app.schemas import ExecutionEvent, ResearchResponse, ResearchSummary, Source
from app.utils.logging import get_logger

logger = get_logger(__name__)


def _as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes; treat stored values as UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def serialize_research(record: ResearchHistory) -> ResearchResponse:
    """Convert an ORM record into the API response schema."""
    events: list[ExecutionEvent] = []
    for raw_event in record.execution_steps or []:
        try:
            events.append(ExecutionEvent.model_validate(raw_event))
        except Exception:
            logger.warning("Skipping malformed event in research %s", record.id)

    sources: list[Source] = []
    for raw_source in record.sources or []:
        try:
            sources.append(Source.model_validate(raw_source))
        except Exception:
            logger.warning("Skipping malformed source in research %s", record.id)

    return ResearchResponse(
        id=record.id or 0,
        user_task=record.user_task,
        status=record.status,
        final_answer=record.final_answer,
        execution_steps=events,
        sources=sources,
        error=record.error,
        created_at=_as_utc(record.created_at),
        completed_at=_as_utc(record.completed_at) if record.completed_at else None,
    )


def serialize_summary(record: ResearchHistory) -> ResearchSummary:
    return ResearchSummary(
        id=record.id or 0,
        user_task=record.user_task,
        status=record.status,
        error=record.error,
        created_at=_as_utc(record.created_at),
        completed_at=_as_utc(record.completed_at) if record.completed_at else None,
    )


def create_research_record(db: Session, task: str) -> ResearchHistory:
    """Insert a pending research record and return it."""
    record = ResearchHistory(
        user_task=task,
        status="pending",
        final_answer=None,
        execution_steps=[],
        sources=[],
        error=None,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_research(db: Session, limit: int = 25) -> list[ResearchHistory]:
    statement = (
        select(ResearchHistory)
        .order_by(ResearchHistory.created_at.desc(), ResearchHistory.id.desc())
        .limit(limit)
    )
    return list(db.scalars(statement).all())


def _persist_event(research_id: int, event: dict[str, Any]) -> None:
    """Upsert a single execution event so pollers see live progress."""
    with SessionLocal() as db:
        record = db.get(ResearchHistory, research_id)
        if record is None:
            return
        steps = list(record.execution_steps or [])
        for index, existing in enumerate(steps):
            if existing.get("event_id") == event.get("event_id"):
                steps[index] = event
                break
        else:
            steps.append(event)
        record.execution_steps = steps
        if record.status == "pending":
            record.status = "running"
        db.commit()


def run_research_job(research_id: int) -> None:
    """Run the agent for a saved record and persist progress and outcome.

    Safe to run in a background task: all exceptions are caught and recorded
    as a failed research entry.
    """
    settings = get_settings()
    with SessionLocal() as db:
        record = db.get(ResearchHistory, research_id)
        if record is None:
            return
        task = record.user_task
        record.status = "running"
        db.commit()

    started = time.perf_counter()
    try:
        result = run_research_agent(
            task,
            event_callback=lambda event: _persist_event(research_id, event),
            settings=settings,
        )
    except Exception:
        logger.exception("Unexpected failure while running research job %s", research_id)
        message = "The research task failed unexpectedly. Please try again."
        now = datetime.now(timezone.utc)
        failure_event = {
            "event_id": f"evt_{uuid.uuid4().hex[:12]}",
            "type": "error",
            "message": message,
            "tool_name": None,
            "status": "failed",
            "timestamp": now.isoformat(),
            "details": None,
        }
        with SessionLocal() as db:
            record = db.get(ResearchHistory, research_id)
            if record is None:
                return
            steps = list(record.execution_steps or [])
            steps.append(failure_event)
            record.execution_steps = steps
            record.status = "failed"
            record.error = message
            record.completed_at = now
            db.commit()
        return

    with SessionLocal() as db:
        record = db.get(ResearchHistory, research_id)
        if record is None:
            return
        record.final_answer = result.final_answer
        record.execution_steps = result.events
        record.sources = result.sources
        record.status = result.status if result.status in ("completed", "failed") else "failed"
        record.error = result.error
        record.completed_at = datetime.now(timezone.utc)
        db.commit()
        logger.info(
            "Research %s finished: status=%s iterations=%s tools=%s duration_ms=%s",
            research_id,
            record.status,
            result.iterations,
            ",".join(result.selected_tools) or "none",
            int((time.perf_counter() - started) * 1000),
        )
