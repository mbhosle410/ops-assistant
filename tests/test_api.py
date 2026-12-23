import pytest
from fastapi.testclient import TestClient

from ops_assistant.api import app


@pytest.fixture
def client(runbooks):
    with TestClient(app) as c:
        yield c


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_ask_returns_answer_and_sources_and_logs_the_question(client):
    response = client.post("/ask", json={"question": "certificate expired error in the browser"})
    assert response.status_code == 200
    body = response.json()
    assert body["sources"][0]["runbook"] == "tls-certificate-expiry"
    assert body["llm"] == "offline"

    logged = client.get("/questions").json()["items"]
    assert logged[0]["id"] == body["question_id"]


def test_ask_validates_input(client):
    assert client.post("/ask", json={"question": "hi"}).status_code == 422
    assert client.post("/ask", json={}).status_code == 422


def test_runbooks_keyset_pagination(client):
    first = client.get("/runbooks", params={"limit": 4}).json()
    assert len(first["items"]) == 4
    second = client.get("/runbooks", params={"limit": 4, "after_id": first["next_after_id"]}).json()
    assert len(second["items"]) == 2 and second["next_after_id"] is None
    ids = [r["id"] for r in first["items"] + second["items"]]
    assert ids == sorted(set(ids))
    assert all(r["chunks"] >= 1 for r in first["items"])


def test_questions_pagination_newest_first(client):
    for q in ["purge the CDN cache", "lambda throttling rate exceeded", "roll back a bad deploy"]:
        client.post("/ask", json={"question": q})
    page = client.get("/questions", params={"limit": 2}).json()
    assert [q["question"] for q in page["items"]] == ["roll back a bad deploy", "lambda throttling rate exceeded"]
    older = client.get("/questions", params={"limit": 2, "before_id": page["next_before_id"]}).json()
    assert [q["question"] for q in older["items"]] == ["purge the CDN cache"]


def test_stats(client):
    for q in ["purge the CDN cache", "CDN cache shows an old page", "mongodb connection timed out"]:
        client.post("/ask", json={"question": q})
    stats = client.get("/stats").json()
    assert stats["questions"] == 3
    assert stats["p95_latency_ms"] >= stats["p50_latency_ms"] > 0
    assert stats["questions_per_day"][0]["questions"] == 3
    top = stats["top_runbooks"][0]
    assert (top["slug"], top["questions"], top["rank"]) == ("cdn-cache-purge", 2, 1)
