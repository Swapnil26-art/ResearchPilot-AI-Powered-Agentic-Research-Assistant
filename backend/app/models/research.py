"""SQLAlchemy model for saved research tasks."""

from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ResearchHistory(Base):
    """One research task together with its execution trace and final report."""

    __tablename__ = "research_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_task: Mapped[str] = mapped_column(Text, nullable=False)
    final_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    # List of execution events (event_id, type, message, tool_name, status, ...)
    execution_steps: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # List of web sources actually returned by the search tool
    sources: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    # pending | running | completed | failed
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
