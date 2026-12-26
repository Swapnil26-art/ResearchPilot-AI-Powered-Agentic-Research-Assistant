"""Shared pytest fixtures.

Environment variables are set BEFORE the application is imported so tests use
an isolated SQLite file and never depend on real Groq / Tavily credentials.
"""

import os
import sys
from collections.abc import Generator
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
BACKEND_DIR = TESTS_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_PATH = TESTS_DIR / "test_researchpilot.db"

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["GROQ_API_KEY"] = ""
os.environ["TAVILY_API_KEY"] = ""
os.environ["FRONTEND_ORIGIN"] = "http://localhost:5173"
os.environ["MAX_AGENT_ITERATIONS"] = "6"
os.environ["MAX_SEARCH_RESULTS"] = "4"
os.environ["MAX_REQUEST_BYTES"] = "128000"
os.environ["LOG_LEVEL"] = "WARNING"

from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.database import Base, engine, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _remove_test_database_files() -> Generator[None, None, None]:
    yield
    engine.dispose()
    for suffix in ("", "-wal", "-shm"):
        path = Path(str(TEST_DB_PATH) + suffix)
        if path.exists():
            try:
                path.unlink()
            except OSError:
                pass


@pytest.fixture(autouse=True)
def _fresh_database() -> Generator[None, None, None]:
    Base.metadata.drop_all(bind=engine)
    init_db()
    yield


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def settings_no_keys() -> Settings:
    """Settings with no LLM or search credentials, ignoring any local .env file."""
    return Settings(
        _env_file=None,
        groq_api_key=None,
        tavily_api_key=None,
        max_agent_iterations=6,
        max_search_results=4,
    )
