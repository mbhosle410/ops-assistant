"""Add an HNSW index for cosine similarity search on chunk embeddings.

Without it, every search compares the question with every chunk (a sequential
scan). HNSW is an approximate nearest-neighbour graph: much faster on big
tables, at the cost of sometimes missing the exact best match.

Revision ID: 0002
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX ix_runbook_chunks_embedding_hnsw ON runbook_chunks "
        "USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.drop_index("ix_runbook_chunks_embedding_hnsw", table_name="runbook_chunks")
