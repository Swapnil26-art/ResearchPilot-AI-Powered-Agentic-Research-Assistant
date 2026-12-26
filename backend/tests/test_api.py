"""API tests for ResearchPilot.

The agent is replaced by a deterministic fake in most tests so no external
services are contacted. One test deliberately runs the real agent without a
Groq key to verify graceful degradation.
"""

import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.agents.research_agent import AgentRunResult
from app.api import routes
from app.config import Settings
from app.database import SessionLocal
from app.models.research import ResearchHistory
from app.services import research_service

MOCK_FINAL_ANSWER = "## LangGraph vs CrewAI\n\n- **LangGraph**: low-level control.\n- **CrewAI**: role-based crews."
MOCK_SOURCES = [
    {
        "title": "LangGraph documentation",
        "url": "https://langchain-ai.github.io/langgraph/",
        "snippet": "LangGraph is a framework for stateful agents.",
    }
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def install_fake_agent(
    monkeypatch: pytest.MonkeyPatch,
    *,
    status: str = "completed",
    final_answer: str | None = MOCK_FINAL_ANSWER,
    sources: list[dict[str, str]] | None = None,
    error: str | None = None,
    delay: float = 0.0,
    on_start: Callable[[], None] | None = None,
) -> dict[str, Any]:
    """Replace the real agent with a fake that emits realistic execution events."""
    calls: dict[str, Any] = {"count": 0, "tasks": []}

    def fake_run_research_agent(task: str, *, event_callback: Any = None, **_: Any) -> AgentRunResult:
        calls["count"] += 1
        calls["tasks"].append(task)
        if on_start is not None:
            on_start()
        events: list[dict[str, Any]] = []

        def emit(event: dict[str, Any]) -> None:
            for index, existing in enumerate(events):
                if existing["event_id"] == event["event_id"]:
                    events[index] = event
                    break
            else:
                events.append(event)
            if event_callback is not None:
                event_callback(event)

        analysis = {
            "event_id": "evt_analysis",
            "type": "analysis",
            "message": "Analyzing your research request.",
            "tool_name": None,
            "status": "running",
            "timestamp": _now(),
            "details": None,
        }
        emit(analysis)
        if delay:
            time.sleep(delay)
        emit(
            {
                **analysis,
                "message": "Request analyzed. Deciding which tools, if any, are needed.",
                "status": "completed",
            }
        )

        if status == "completed":
            tool_event = {
                "event_id": "evt_tool_1",
                "type": "tool",
                "message": "Searching the web.",
                "tool_name": "web_search",
                "status": "running",
                "timestamp": _now(),
                "details": {"tool_label": "Web Search"},
            }
            emit(tool_event)
            if delay:
                time.sleep(delay)
            emit(
                {
                    **tool_event,
                    "message": "Found 1 result.",
                    "status": "completed",
                    "details": {"tool_label": "Web Search", "summary": "Found 1 result."},
                }
            )
            final_event = {
                "event_id": "evt_final",
                "type": "final_answer",
                "message": "Preparing your final report.",
                "tool_name": None,
                "status": "running",
                "timestamp": _now(),
                "details": None,
            }
            emit(final_event)
            emit({**final_event, "message": "Final answer generated.", "status": "completed"})
        else:
            emit(
                {
                    "event_id": "evt_error",
                    "type": "error",
                    "message": error or "The AI model request failed.",
                    "tool_name": None,
                    "status": "failed",
                    "timestamp": _now(),
                    "details": None,
                }
            )

        return AgentRunResult(
            status=status,
            final_answer=final_answer if status == "completed" else None,
            events=events,
            sources=(sources if sources is not None else MOCK_SOURCES) if status == "completed" else [],
            tool_results=[],
            selected_tools=["web_search"] if status == "completed" else [],
            iterations=1 if status == "completed" else 0,
            error=error if status != "completed" else None,
        )

    monkeypatch.setattr(research_service, "run_research_agent", fake_run_research_agent)
    return calls


def _poll_until_terminal(client: TestClient, research_id: int, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    body: dict[str, Any] = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/history/{research_id}")
        assert response.status_code == 200
        body = response.json()
        if body["status"] in ("completed", "failed"):
            return body
        time.sleep(0.05)
    raise AssertionError(f"Research {research_id} did not finish in time: {body}")


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


def test_health_endpoint_without_api_keys(client: TestClient) -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["app"] == "ResearchPilot API"
    assert body["llm"] == {
        "provider": "groq",
        "model": "openai/gpt-oss-120b",
        "configured": False,
        "timeout_seconds": 30.0,
    }
    assert body["web_search"] == {"provider": "tavily", "configured": False, "max_results": 4}
    assert body["agent_operational"] is False
    assert body["max_agent_iterations"] == 6
    assert "GROQ_API_KEY" not in response.text
    assert "TAVILY_API_KEY" not in response.text


def test_health_reports_configured_services_without_leaking_secrets(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret_settings = Settings(
        _env_file=None,
        groq_api_key="gsk_super_secret_groq_value",
        tavily_api_key="tvly_super_secret_tavily_value",
    )
    monkeypatch.setattr(routes, "get_settings", lambda: secret_settings)

    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["llm"]["configured"] is True
    assert body["web_search"]["configured"] is True
    assert body["agent_operational"] is True
    assert "gsk_super_secret_groq_value" not in response.text
    assert "tvly_super_secret_tavily_value" not in response.text


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["health"] == "/api/health"


# ---------------------------------------------------------------------------
# Request validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"task": ""},
        {"task": "   "},
        {"task": "ab"},
        {"task": "  a  "},
        {"task": "x" * 8001},
        {"task": "Valid task", "extra_field": "not allowed"},
        {"task": 123},
    ],
)
def test_research_request_validation(client: TestClient, payload: dict[str, Any]) -> None:
    response = client.post("/api/research", json=payload)
    assert response.status_code == 422
    assert client.get("/api/history").json() == []


def test_malformed_json_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/api/research",
        content="{not valid json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_request_size_limit(client: TestClient) -> None:
    response = client.post("/api/research", json={"task": "x" * 150_000})
    assert response.status_code == 413
    assert "too large" in response.json()["detail"].lower()


def test_cors_allows_configured_frontend_origin(client: TestClient) -> None:
    allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"

    blocked = client.get("/api/health", headers={"Origin": "http://evil.example"})
    assert blocked.headers.get("access-control-allow-origin") is None

    preflight = client.options(
        "/api/research",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == "http://localhost:5173"


# ---------------------------------------------------------------------------
# Research execution and persistence
# ---------------------------------------------------------------------------


def test_research_endpoint_runs_agent_and_persists_result(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = install_fake_agent(monkeypatch)

    response = client.post("/api/research", json={"task": "  Research LangGraph vs CrewAI  "})

    assert response.status_code == 201
    body = response.json()
    assert body["id"] >= 1
    assert body["user_task"] == "Research LangGraph vs CrewAI"
    assert body["status"] == "completed"
    assert body["final_answer"] == MOCK_FINAL_ANSWER
    assert body["error"] is None
    assert body["sources"] == MOCK_SOURCES
    assert [event["event_id"] for event in body["execution_steps"]] == [
        "evt_analysis",
        "evt_tool_1",
        "evt_final",
    ]
    assert all(event["status"] == "completed" for event in body["execution_steps"])
    assert body["created_at"].endswith("Z")
    assert body["completed_at"].endswith("Z")
    assert calls["count"] == 1
    assert calls["tasks"] == ["Research LangGraph vs CrewAI"]

    # The result is persisted in SQLite and can be read back via the API and directly.
    detail = client.get(f"/api/history/{body['id']}")
    assert detail.status_code == 200
    assert detail.json()["final_answer"] == MOCK_FINAL_ANSWER

    with SessionLocal() as db:
        record = db.scalars(select(ResearchHistory)).one()
        assert record.id == body["id"]
        assert record.user_task == "Research LangGraph vs CrewAI"
        assert record.status == "completed"
        assert record.final_answer == MOCK_FINAL_ANSWER
        assert record.sources == MOCK_SOURCES
        assert len(record.execution_steps) == 3
        assert record.completed_at is not None


def test_research_async_mode_returns_immediately_and_updates_via_polling(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    install_fake_agent(monkeypatch, delay=0.05)

    response = client.post("/api/research?wait=false", json={"task": "Research LangGraph quickly"})

    assert response.status_code == 202
    body = response.json()
    assert body["status"] in ("pending", "running", "completed")
    research_id = body["id"]

    final = _poll_until_terminal(client, research_id)
    assert final["status"] == "completed"
    assert final["final_answer"] == MOCK_FINAL_ANSWER
    assert [event["event_id"] for event in final["execution_steps"]] == [
        "evt_analysis",
        "evt_tool_1",
        "evt_final",
    ]


def test_live_events_are_visible_while_agent_is_running(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While a job is running in another thread, GET /api/history/{id} exposes partial progress."""
    import threading

    started = threading.Event()
    release = threading.Event()
    final_event = {
        "event_id": "evt_live_final",
        "type": "final_answer",
        "message": "Final answer generated.",
        "tool_name": None,
        "status": "completed",
        "timestamp": _now(),
        "details": None,
    }

    def fake_run(task: str, *, event_callback: Any = None, **_: Any) -> AgentRunResult:
        assert event_callback is not None
        collected: dict[str, dict[str, Any]] = {}

        def emit(event: dict[str, Any]) -> None:
            collected[event["event_id"]] = event
            event_callback(event)

        emit(
            {
                "event_id": "evt_live_1",
                "type": "analysis",
                "message": "Analyzing your research request.",
                "tool_name": None,
                "status": "running",
                "timestamp": _now(),
                "details": None,
            }
        )
        started.set()
        assert release.wait(timeout=5), "test never released the fake agent"
        emit(
            {
                "event_id": "evt_live_1",
                "type": "analysis",
                "message": "Request analyzed.",
                "tool_name": None,
                "status": "completed",
                "timestamp": _now(),
                "details": None,
            }
        )
        emit(final_event)
        return AgentRunResult(
            status="completed",
            final_answer="Live result.",
            events=list(collected.values()),
            sources=[],
            tool_results=[],
            selected_tools=[],
            iterations=0,
            error=None,
        )

    monkeypatch.setattr(research_service, "run_research_agent", fake_run)
    with SessionLocal() as db:
        research_id = research_service.create_research_record(db, "Show live progress").id

    worker = threading.Thread(target=research_service.run_research_job, args=(research_id,), daemon=True)
    worker.start()
    try:
        assert started.wait(timeout=5), "fake agent did not start"

        snapshot = client.get(f"/api/history/{research_id}").json()
        assert snapshot["status"] == "running"
        assert [event["event_id"] for event in snapshot["execution_steps"]] == ["evt_live_1"]
        assert snapshot["execution_steps"][0]["status"] == "running"
        assert snapshot["final_answer"] is None
    finally:
        release.set()
        worker.join(timeout=5)

    assert not worker.is_alive()
    final = client.get(f"/api/history/{research_id}").json()
    assert final["status"] == "completed"
    assert final["final_answer"] == "Live result."
    assert [(event["event_id"], event["status"]) for event in final["execution_steps"]] == [
        ("evt_live_1", "completed"),
        ("evt_live_final", "completed"),
    ]


def test_research_failure_is_persisted(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_agent(
        monkeypatch,
        status="failed",
        error="The AI model rejected the API key. Check GROQ_API_KEY in backend/.env.",
    )

    response = client.post("/api/research", json={"task": "Research LangGraph"})

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["final_answer"] is None
    assert body["sources"] == []
    assert "GROQ_API_KEY" in body["error"]
    assert body["execution_steps"][-1]["type"] == "error"
    assert body["execution_steps"][-1]["status"] == "failed"

    history = client.get("/api/history").json()
    assert len(history) == 1
    assert history[0]["status"] == "failed"
    assert "GROQ_API_KEY" in history[0]["error"]


def test_research_without_groq_key_returns_failed_record(client: TestClient) -> None:
    """Real agent, no monkeypatching: missing API key must fail clearly, not crash."""
    response = client.post("/api/research", json={"task": "Research LangGraph and compare it with CrewAI"})

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert body["final_answer"] is None
    assert "GROQ_API_KEY" in body["error"]
    assert [event["type"] for event in body["execution_steps"]] == ["analysis", "error"]
    assert body["execution_steps"][-1]["status"] == "failed"
    assert "Traceback" not in response.text


def test_unexpected_agent_exception_is_recorded_as_failed(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def exploding_agent(*_: Any, **__: Any) -> AgentRunResult:
        raise RuntimeError("internal database explosion")

    monkeypatch.setattr(research_service, "run_research_agent", exploding_agent)

    response = client.post("/api/research", json={"task": "Research something"})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "failed"
    assert "internal database explosion" not in response.text
    assert "Traceback" not in response.text
    assert body["error"] == "The research task failed unexpectedly. Please try again."
    assert body["execution_steps"][-1]["type"] == "error"


# ---------------------------------------------------------------------------
# History: list, get, delete
# ---------------------------------------------------------------------------


def test_history_list_get_and_delete(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_agent(monkeypatch)

    first = client.post("/api/research", json={"task": "First research task"}).json()
    second = client.post("/api/research", json={"task": "Second research task"}).json()

    history = client.get("/api/history")
    assert history.status_code == 200
    items = history.json()
    assert [item["id"] for item in items] == [second["id"], first["id"]]  # newest first
    assert items[0]["user_task"] == "Second research task"
    assert items[0]["status"] == "completed"
    assert "final_answer" not in items[0]  # summary schema keeps the list light

    limited = client.get("/api/history?limit=1")
    assert [item["id"] for item in limited.json()] == [second["id"]]

    assert client.get("/api/history?limit=0").status_code == 422
    assert client.get("/api/history?limit=101").status_code == 422

    detail = client.get(f"/api/history/{first['id']}")
    assert detail.status_code == 200
    assert detail.json()["user_task"] == "First research task"

    deleted = client.delete(f"/api/history/{first['id']}")
    assert deleted.status_code == 204
    assert deleted.content == b""

    assert client.get(f"/api/history/{first['id']}").status_code == 404
    assert client.delete(f"/api/history/{first['id']}").status_code == 404
    assert [item["id"] for item in client.get("/api/history").json()] == [second["id"]]

    with SessionLocal() as db:
        remaining = db.scalars(select(ResearchHistory)).all()
        assert [record.id for record in remaining] == [second["id"]]


def test_history_not_found_and_invalid_ids(client: TestClient) -> None:
    assert client.get("/api/history").json() == []
    missing = client.get("/api/history/9999")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Research entry not found."}
    assert client.delete("/api/history/9999").status_code == 404
    assert client.get("/api/history/not-a-number").status_code == 422
    assert client.get("/api/history/0").status_code == 422
    assert client.delete("/api/history/-1").status_code == 422


def test_health_still_works_after_deleting_history(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    install_fake_agent(monkeypatch)
    created = client.post("/api/research", json={"task": "Temporary task"}).json()
    assert client.delete(f"/api/history/{created['id']}").status_code == 204
    assert client.get("/api/health").status_code == 200
