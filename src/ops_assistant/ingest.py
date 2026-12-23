"""Load markdown runbooks into Postgres.

Run it with:  python -m ops_assistant.ingest  (or `ops-ingest` in Docker)

It's safe to run again: a file whose content hash hasn't changed is skipped,
and a changed file has its chunks replaced in one transaction.
"""

import argparse
import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .chunking import chunk_text, title_of
from .config import Settings, get_settings
from .db import get_sessionmaker
from .embeddings import Embedder, get_embedder
from .models import Runbook, RunbookChunk

log = logging.getLogger(__name__)


@dataclass
class IngestReport:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0


def ingest_directory(
    session: Session,
    folder: Path,
    embedder: Embedder,
    settings: Settings | None = None,
    force: bool = False,
) -> IngestReport:
    """Sync the database with the .md files in `folder`.

    force=True re-chunks every file, e.g. after changing the chunk size or embedder.
    """
    settings = settings or get_settings()
    report = IngestReport()
    existing = {rb.slug: rb for rb in session.scalars(select(Runbook))}
    seen: set[str] = set()

    for path in sorted(folder.glob("*.md")):
        content = path.read_text(encoding="utf-8")
        slug = path.stem
        seen.add(slug)
        digest = hashlib.sha256(content.encode()).hexdigest()

        runbook = existing.get(slug)
        if runbook and runbook.content_hash == digest and not force:
            report.unchanged += 1
            continue

        if runbook is None:
            runbook = Runbook(slug=slug)
            session.add(runbook)
            report.added += 1
        else:
            report.updated += 1

        runbook.title = title_of(content, fallback=slug)
        runbook.content = content
        runbook.content_hash = digest

        texts = chunk_text(content, settings.chunk_size, settings.chunk_overlap)
        # Embed each chunk with its runbook title, so a chunk from the middle of
        # "Purge the CDN cache" still matches a question about the CDN.
        vectors = embedder.embed([f"{runbook.title}\n{text}" for text in texts])
        if runbook.id is not None:
            # Delete the old chunks first. If we only replaced the list, the ORM
            # would insert the new rows before deleting the old ones and break
            # the unique (runbook_id, position) constraint.
            session.execute(delete(RunbookChunk).where(RunbookChunk.runbook_id == runbook.id))
            session.expire(runbook, ["chunks"])
        runbook.chunks = [
            RunbookChunk(position=i, text=text, embedding=vector)
            for i, (text, vector) in enumerate(zip(texts, vectors))
        ]

    # Files that were deleted from the folder are removed from the database too.
    gone = set(existing) - seen
    if gone:
        session.execute(delete(Runbook).where(Runbook.slug.in_(gone)))
        report.removed = len(gone)

    session.commit()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Load runbooks into Postgres.")
    parser.add_argument("--force", action="store_true", help="re-chunk files even if unchanged")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    with get_sessionmaker()() as session:
        report = ingest_directory(
            session, settings.runbooks_dir, get_embedder(settings), settings, force=args.force
        )
    log.info("ingest done: %s", report)


if __name__ == "__main__":
    main()
