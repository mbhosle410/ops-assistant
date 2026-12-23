"""Show how the HNSW index changes the similarity search plan.

Six runbooks are too few for Postgres to bother with an index, so this script
makes a scratch table with N fake embedding vectors, runs EXPLAIN ANALYZE on the same
search with and without an HNSW index, then drops the table.

    DATABASE_URL=postgresql+psycopg://ops:ops@localhost:5432/ops python scripts/explain_search.py --rows 50000
"""

import argparse
import random
import re
import time

from sqlalchemy import create_engine, text

from ops_assistant.config import get_settings

DIM = 384


def unit(v: list[float]) -> str:
    norm = sum(x * x for x in v) ** 0.5
    return "[" + ",".join(f"{x / norm:.5f}" for x in v) + "]"


# Real embeddings form clusters (texts about the same topic sit together), so the
# fake data does too: 500 topic centres, each row a centre plus noise. Purely
# random vectors are the worst case for an approximate index and unlike real data.
CENTRES = []


def clustered_vector(noise: float = 0.6) -> str:
    centre = random.choice(CENTRES)
    return unit([c + random.gauss(0, noise / DIM**0.5) for c in centre])


def explain(conn, query_vector: str) -> list[str]:
    rows = conn.execute(
        text(
            "EXPLAIN (ANALYZE, BUFFERS OFF) "
            "SELECT id FROM bench_chunks ORDER BY embedding <=> CAST(:q AS vector) LIMIT 5"
        ),
        {"q": query_vector},
    )
    # Shorten the 384 numbers of the query vector so the plan is readable.
    return [re.sub(r"'\[[^\]]{40,}\]'", "'[...]'", r[0]) for r in rows]


SEARCH = text("SELECT id FROM bench_chunks ORDER BY embedding <=> CAST(:q AS vector) LIMIT 5")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rows", type=int, default=50_000)
    args = parser.parse_args()
    random.seed(1)
    CENTRES.extend([random.gauss(0, 1) for _ in range(DIM)] for _ in range(500))

    engine = create_engine(get_settings().database_url)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.execute(text("DROP TABLE IF EXISTS bench_chunks"))
        conn.execute(text(f"CREATE TABLE bench_chunks (id serial PRIMARY KEY, embedding vector({DIM}))"))
        print(f"inserting {args.rows} fake embedding vectors ...")
        for start in range(0, args.rows, 1000):
            batch = [{"e": clustered_vector()} for _ in range(min(1000, args.rows - start))]
            conn.execute(text("INSERT INTO bench_chunks (embedding) VALUES (CAST(:e AS vector))"), batch)
        conn.execute(text("ANALYZE bench_chunks"))

        query = clustered_vector()
        print("\n--- without an index ---")
        print("\n".join(explain(conn, query)))
        exact = set(conn.scalars(SEARCH, {"q": query}))

        started = time.perf_counter()
        conn.execute(text("CREATE INDEX ON bench_chunks USING hnsw (embedding vector_cosine_ops)"))
        print(f"\nbuilt HNSW index in {time.perf_counter() - started:.1f}s")
        conn.execute(text("ANALYZE bench_chunks"))

        print("\n--- with an HNSW index ---")
        print("\n".join(explain(conn, query)))
        # HNSW is approximate: check how many of the true top 5 it found.
        # ef_search is how many candidates it keeps while searching (default 40).
        for ef in (40, 100, 400):
            conn.execute(text(f"SET LOCAL hnsw.ef_search = {ef}"))
            started = time.perf_counter()
            approx = set(conn.scalars(SEARCH, {"q": query}))
            ms = (time.perf_counter() - started) * 1000
            print(f"ef_search={ef:>3}: found {len(exact & approx)} of the exact top 5 in {ms:.1f} ms")
        conn.execute(text("DROP TABLE bench_chunks"))


if __name__ == "__main__":
    main()
