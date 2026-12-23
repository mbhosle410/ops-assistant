"""Test setup: a real PostgreSQL with pgvector, migrated with Alembic.

- If TEST_DATABASE_URL is set (GitHub Actions does this), use that database.
- Otherwise start a throwaway pgvector container with Testcontainers.
"""

import os
import shutil
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def database_url():
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        # The tests drop every table, so never let them near a real database.
        if not url.rsplit("/", 1)[-1].endswith("test"):
            raise RuntimeError("TEST_DATABASE_URL must point at a database whose name ends in 'test'")
        yield url
        return
    try:
        from testcontainers.community.postgres import PostgresContainer
    except ImportError:  # older testcontainers
        from testcontainers.postgres import PostgresContainer

    with PostgresContainer("pgvector/pgvector:pg16", driver="psycopg") as pg:
        yield pg.get_connection_url()


@pytest.fixture(scope="session", autouse=True)
def migrated(database_url):
    os.environ["DATABASE_URL"] = database_url
    os.environ["LOGS_DIR"] = str(ROOT / "sample_logs")
    os.environ["RUNBOOKS_DIR"] = str(ROOT / "runbooks")
    os.environ["LLM_PROVIDER"] = "offline"
    os.environ["EMBEDDING_PROVIDER"] = "hashing"

    from ops_assistant.config import get_settings
    from ops_assistant.db import get_engine

    get_settings.cache_clear()
    get_engine.cache_clear()

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.downgrade(cfg, "base")  # start clean even on a reused database
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    from ops_assistant.db import get_engine

    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE question_sources, questions, runbook_chunks, runbooks RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def settings():
    from ops_assistant.config import get_settings

    return get_settings()


@pytest.fixture
def embedder():
    from ops_assistant.embeddings import HashingEmbedder

    return HashingEmbedder()


@pytest.fixture
def session_factory():
    from ops_assistant.db import get_sessionmaker

    return get_sessionmaker()


@pytest.fixture
def session(session_factory):
    with session_factory() as s:
        yield s


@pytest.fixture
def runbooks(session, embedder, settings):
    """The sample runbooks, loaded into the database."""
    from ops_assistant.ingest import ingest_directory

    return ingest_directory(session, ROOT / "runbooks", embedder, settings)


@pytest.fixture
def runbook_copy(tmp_path):
    """A copy of the runbooks folder that a test may change."""
    folder = tmp_path / "runbooks"
    shutil.copytree(ROOT / "runbooks", folder)
    return folder


@pytest.fixture
def toolbox(session_factory, embedder, settings):
    from ops_assistant.tools import ToolBox

    return ToolBox(session_factory, embedder, settings)
