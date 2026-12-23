# Stage 1: build wheels for the app and its dependencies.
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml ./
COPY src ./src
# The [llm] extra adds the openai client, used only when LLM_PROVIDER=openai.
RUN pip wheel --no-cache-dir --wheel-dir /wheels ".[llm]"

# Stage 2: a slim runtime image with no compilers or build files.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels \
    && useradd --create-home --uid 1000 app
COPY alembic.ini ./
COPY migrations ./migrations
COPY runbooks ./runbooks
COPY sample_logs ./sample_logs
USER app
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
# Apply migrations, load the runbooks (skips unchanged files), then serve.
# Hosts such as Render set PORT; locally it is 8000.
CMD ["sh", "-c", "alembic upgrade head && python -m ops_assistant.ingest && uvicorn ops_assistant.api:app --host 0.0.0.0 --port ${PORT:-8000}"]
