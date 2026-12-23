from sqlalchemy import func, select, text

from ops_assistant.ingest import ingest_directory
from ops_assistant.models import Runbook, RunbookChunk
from ops_assistant.retrieval import search_runbooks


def test_ingest_is_idempotent(session, embedder, settings, runbook_copy):
    first = ingest_directory(session, runbook_copy, embedder, settings)
    assert first.added == 6
    again = ingest_directory(session, runbook_copy, embedder, settings)
    assert (again.added, again.updated, again.unchanged) == (0, 0, 6)


def test_changed_and_deleted_files_are_synced(session, embedder, settings, runbook_copy):
    ingest_directory(session, runbook_copy, embedder, settings)

    (runbook_copy / "cdn-cache-purge.md").write_text("# Purge the CDN cache\n\nNew, shorter steps.\n")
    (runbook_copy / "lambda-throttling.md").unlink()
    report = ingest_directory(session, runbook_copy, embedder, settings)

    assert (report.updated, report.removed) == (1, 1)
    cdn = session.scalar(select(Runbook).where(Runbook.slug == "cdn-cache-purge"))
    assert [c.text for c in cdn.chunks] == ["# Purge the CDN cache\n\nNew, shorter steps."]
    assert session.scalar(select(func.count()).select_from(Runbook)) == 5


def test_force_rechunks_unchanged_files(session, embedder, settings, runbook_copy):
    ingest_directory(session, runbook_copy, embedder, settings)
    report = ingest_directory(session, runbook_copy, embedder, settings, force=True)
    assert report.updated == 6


def test_search_finds_the_right_runbook(session, embedder, runbooks):
    hits = search_runbooks(session, embedder, "How do I purge the CDN cache for one article?")
    assert hits[0].runbook_slug == "cdn-cache-purge"
    assert hits == sorted(hits, key=lambda h: h.score, reverse=True)


def test_search_returns_nothing_for_off_topic_question(session, embedder, runbooks):
    assert search_runbooks(session, embedder, "What is the capital of France?") == []


def test_hnsw_index_exists(session):
    indexes = session.scalars(
        text("SELECT indexname FROM pg_indexes WHERE tablename = 'runbook_chunks'")
    ).all()
    assert "ix_runbook_chunks_embedding_hnsw" in indexes


def test_chunks_are_deleted_with_their_runbook(session, runbooks):
    session.execute(text("DELETE FROM runbooks WHERE slug = 'cdn-cache-purge'"))
    session.commit()
    remaining = session.scalars(select(RunbookChunk.text)).all()
    assert remaining and not any("create-invalidation" in t for t in remaining)
