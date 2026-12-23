# Ops assistant

**Live demo:** [ops-assistant-ifq6.onrender.com/docs](https://ops-assistant-ifq6.onrender.com/docs).
Try `GET /runbooks` or `POST /ask` from the docs page. It uses the built-in offline
planner, so it needs no API key. It's on a free plan, so the first visit after 15 idle minutes takes
about a minute to wake it. [How it's deployed](#deploy-a-free-live-demo).

An on-call helper. Ask it a question like "What went wrong in checkout.csv?" and it
reads the log file, finds the most common error, searches the team's runbooks for
that error and answers with the steps and the runbook it used.

It's a small backend that puts several things in one place:

- **RAG in PostgreSQL:** runbooks are split into chunks, embedded and stored with
  [pgvector](https://github.com/pgvector/pgvector), then searched by cosine similarity
  with an HNSW index.
- **An agent loop written by hand:** the model asks for tools, the code runs them and
  sends the results back, until the model answers.
- **An MCP server:** the same two tools, served over the Model Context Protocol, so
  Claude Desktop or Cursor can use them too.
- **A FastAPI service:** `POST /ask`, keyset pagination, and SQL usage analytics
  (`percentile_cont`, window functions).
- **The usual backbone:** SQLAlchemy 2, Alembic migrations, Docker Compose, pytest
  against a real Postgres, and GitHub Actions.

It runs with **no API key**: the default embedder and planner work offline. Point it at
OpenAI, or a local model through Ollama, with two environment variables.

## Architecture

```
                ┌──────────────────────── FastAPI ────────────────────────┐
 POST /ask ───▶ │  agent loop ──▶ LLM (offline planner | OpenAI | Ollama) │
                │      │                                                  │
                │      ├─▶ search_runbooks ─▶ embed ─▶ pgvector search ─┐ │
                │      └─▶ summarize_logs  ─▶ CSV in LOGS_DIR only      │ │
                │                                                       │ │
 GET /stats ──▶ │  SQL analytics  ◀──── questions, question_sources ◀───┘ │
                └─────────────────────────────────────────────────────────┘
                                         │
 Claude Desktop ──▶ MCP server ──────────┘ (same ToolBox, same database)
```

## Run it

You need Docker.

```bash
docker compose up --build
```

On start the app runs the migrations, loads the runbooks in `runbooks/` and serves on
port 8000. Open http://localhost:8000/docs for the OpenAPI page, or:

```bash
curl -s -X POST localhost:8000/ask -H 'content-type: application/json' \
  -d '{"question": "What went wrong in checkout.csv?"}'

curl -s localhost:8000/stats
curl -s 'localhost:8000/runbooks?limit=3'
curl -s 'localhost:8000/questions?limit=5'
```

### Use a real model

```bash
# OpenAI
LLM_PROVIDER=openai OPENAI_API_KEY=sk-... docker compose up --build

# Ollama on your Mac (free): ollama pull llama3.1, then
LLM_PROVIDER=openai LLM_BASE_URL=http://host.docker.internal:11434/v1 \
  LLM_MODEL=llama3.1 OPENAI_API_KEY=ollama docker compose up --build
```

The model has to support tool calling. Embeddings stay on the offline embedder unless
you also set `EMBEDDING_PROVIDER=openai`; after switching embedders, re-embed with
`python -m ops_assistant.ingest --force`, because vectors from two embedders can't be
compared.

### Run without Docker for the app

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,llm]"
docker compose up -d db
cp .env.example .env            # DATABASE_URL points at the compose database
alembic upgrade head
python -m ops_assistant.ingest
uvicorn ops_assistant.api:app --reload
```

### Tests

```bash
pytest                          # starts a throwaway pgvector container with Testcontainers
# or, against a database you already have (its name must end in "test"):
TEST_DATABASE_URL=postgresql+psycopg://ops:ops@localhost:5432/ops_test pytest
```

36 tests: chunking, embeddings, the log tool (including path traversal), ingest
(idempotent, updates, deletes), search, the agent loop, every API endpoint, the MCP
server in-process, and the OpenAI client against a stub. CI runs them on every push
with a pgvector service container, then builds the Docker image.

### The MCP server in Claude Desktop

Start the database (`docker compose up -d db`), install the package, then add this to
Claude Desktop's `claude_desktop_config.json` (Settings, Developer, Edit Config):

```json
{
  "mcpServers": {
    "ops-assistant": {
      "command": "/full/path/to/.venv/bin/python",
      "args": ["-m", "ops_assistant.mcp_server"],
      "env": {
        "DATABASE_URL": "postgresql+psycopg://ops:ops@localhost:5432/ops",
        "LOGS_DIR": "/full/path/to/ops-assistant/sample_logs"
      }
    }
  }
}
```

It exposes `search_runbooks(query, k)`, `summarize_logs(path)` and a
`runbook://{slug}` resource. `python -m ops_assistant.mcp_server --http` serves the
same thing over Streamable HTTP on port 8001 (localhost only by default, since it has
no auth).

## Deploy a free live demo

The app runs on Render's free plan with Neon's free Postgres, at no cost. Neon has
pgvector, and Render's own free Postgres is deleted after 30 days, so the database
lives on Neon.

1. In Neon, create a project in AWS Singapore (`ap-southeast-1`) and copy its
   connection string. It looks like
   `postgresql://user:password@ep-....neon.tech/neondb?sslmode=require`.
2. In Render, choose **New > Blueprint**, pick this repository and paste the
   connection string as `DATABASE_URL`. `render.yaml` sets up the rest.
3. On the first start the app runs the migrations (which create the `vector`
   extension), loads the runbooks and serves on Render's port.

The app takes a plain `postgres://` or `postgresql://` URL and adds the psycopg
driver itself. On the free plan the service sleeps after 15 minutes without
traffic, and the next visit takes about a minute to wake it.

## Schema

```
runbooks          id, slug (unique), title, content, content_hash, updated_at
runbook_chunks    id, runbook_id → runbooks (cascade), position, text, embedding vector(384)
                  unique (runbook_id, position), HNSW index on embedding (cosine)
questions         id, question, answer, latency_ms (check >= 0), llm_provider, created_at (indexed)
question_sources  question_id → questions, chunk_id → runbook_chunks, score   (primary key on both)
```

`question_sources` is a many-to-many table: one answer can use several chunks, and one
chunk is used by many answers. `/stats` joins through it to rank runbooks.

## The SQL

`src/ops_assistant/stats.py` keeps the analytics in plain SQL:

- questions per day with `date_trunc` and `GROUP BY`
- p50 and p95 latency with `percentile_cont(...) WITHIN GROUP (ORDER BY latency_ms)`
- runbooks ranked by use with `RANK() OVER (ORDER BY questions DESC)` and each one's
  share with `sum(questions) OVER ()`, counting each question once per runbook
  (`count(DISTINCT q.id)`)

## The index, before and after

Six runbooks are too few for Postgres to use an index, so
`scripts/explain_search.py` fills a scratch table with 50,000 fake 384-dimension
embeddings (grouped into topics, the way real embeddings are) and runs the same search
with and without HNSW:

```
--- without an index ---
Limit  (actual time=34.072..34.075 rows=5)
  ->  Sort  (Sort Method: top-N heapsort)
        ->  Seq Scan on bench_chunks  (actual time=0.007..28.169 rows=50000)
Execution Time: 34.107 ms

--- with an HNSW index ---
Limit  (actual time=0.310..0.326 rows=5)
  ->  Index Scan using bench_chunks_embedding_idx on bench_chunks
        Order By: (embedding <=> '[...]'::vector)
Execution Time: 0.341 ms
ef_search= 40: found 5 of the exact top 5
```

About 100 times faster, and here it still found the exact top 5. Measured on a 4-CPU
Linux VM with the `pgvector/pgvector:pg16` image; numbers on your machine will differ,
so run the script yourself before quoting them. With purely random vectors (no topics)
the same index found only 0 to 2 of the exact top 5, even with `ef_search` raised to
400. HNSW is approximate, and how well it does depends on the data.

## Design choices

- **pgvector, not a separate vector database.** At this size one Postgres holds the
  runbooks, the vectors and the analytics, with joins, transactions and backups for
  free. A dedicated store (Pinecone, Qdrant) is worth it at many millions of vectors or
  with heavy filtering needs.
- **HNSW, not IVFFlat.** HNSW gives better recall for the speed and needs no training
  step, so it can be created on an empty table. It is slower to build and uses more
  memory.
- **Offline embedder and planner by default.** The hashing embedder matches words, not
  meaning, but it is free and gives the same result every time, so tests and demos
  don't depend on a network or a key. A real model plugs in behind the same interface.
- **Chunks follow headings.** Sections are packed together up to about 800 characters,
  and each chunk is embedded with its runbook title, so a "Steps" section still matches
  a question about the CDN.
- **One ToolBox for both the agent and MCP**, so a tool behaves the same everywhere.
- **The log tool can only read inside `LOGS_DIR`.** Paths like `../../etc/passwd` are
  refused, because the model decides what to pass.
- **Tool results are data.** The system prompt says to ignore instructions inside tool
  results, a first defence against prompt injection from documents.
- **Keyset pagination** (`after_id`, `before_id`) instead of `OFFSET`, so deep pages
  stay fast.
- **Idempotent ingest.** A content hash skips unchanged files. Changed files have their
  chunks deleted and rewritten in one transaction.

## What I'd change for production

- Use a real embedding model, and add a small evaluation set (questions with the
  runbook that should come back) to measure retrieval before and after changes.
- Hybrid search: combine Postgres full-text search with vector search, since error
  codes and exact strings match better on keywords.
- Run ingest as a job, not on app start, and track embedding model and version per row.
- Auth on the API and the HTTP MCP server, rate limits per user, and secrets from a
  secrets manager.
- Async SQLAlchemy or a worker pool if model calls get slow, plus timeouts and retries
  around the model.
- Metrics and tracing (request latency, tool calls, tokens and cost per question).
- Rebuild the agent with LangGraph if the flow grows branches, retries or human review.

## Project layout

```
src/ops_assistant/
  api.py          FastAPI app
  agent.py        the tool-calling loop
  llm.py          offline planner and OpenAI-compatible client
  tools.py        search_runbooks and summarize_logs, plus their JSON schemas
  mcp_server.py   MCP server (official Python SDK, v2)
  retrieval.py    pgvector similarity search
  embeddings.py   hashing embedder and OpenAI embedder
  chunking.py     markdown chunking
  ingest.py       load runbooks into Postgres
  logs.py         CSV log summary (also a CLI)
  stats.py        analytics SQL
  models.py       SQLAlchemy models
migrations/       Alembic: 0001 tables, 0002 HNSW index
runbooks/         sample runbooks
sample_logs/      a made-up hour of logs (scripts/make_sample_logs.py)
scripts/          explain_search.py benchmark
tests/            pytest suite
```

The runbooks and the log file are sample data written for this project.

## What I learned

<!-- Two lines per working day: what you built, what surprised you. -->
