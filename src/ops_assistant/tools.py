"""The two tools the assistant can use.

The same functions back the agent (agent.py) and the MCP server
(mcp_server.py), so a tool behaves the same everywhere it is used.
"""

from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from .config import Settings
from .embeddings import Embedder
from .logs import LogAccessError, resolve_inside, summarize_logs
from .retrieval import search_runbooks

# JSON schemas in the OpenAI "tools" format. MCP builds its own from the
# function signatures, so these are only for the hand-written agent loop.
TOOL_SPECS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_runbooks",
            "description": "Search the team's runbooks for steps that match a problem or error message.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The problem or error to look up"},
                    "k": {"type": "integer", "minimum": 1, "maximum": 10, "default": 3},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "summarize_logs",
            "description": "Summarize a CSV log file from the logs folder: counts by level, error rate and top errors.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "File name inside the logs folder, e.g. checkout.csv"}
                },
                "required": ["path"],
            },
        },
    },
]


class ToolBox:
    """Runs tools by name. Errors come back as {"error": ...} so the model can recover."""

    def __init__(self, session_factory: Callable[[], Session], embedder: Embedder, settings: Settings):
        self.session_factory = session_factory
        self.embedder = embedder
        self.settings = settings

    def search_runbooks(self, query: str, k: int = 3) -> dict:
        k = max(1, min(int(k), 10))
        with self.session_factory() as session:
            hits = search_runbooks(session, self.embedder, query, k, self.settings.min_score)
        return {"query": query, "results": [h.as_dict() for h in hits]}

    def summarize_logs(self, path: str) -> dict:
        try:
            return summarize_logs(resolve_inside(self.settings.logs_dir, path))
        except LogAccessError as exc:
            return {"error": str(exc)}

    def call(self, name: str, arguments: dict[str, Any]) -> dict:
        tools = {"search_runbooks": self.search_runbooks, "summarize_logs": self.summarize_logs}
        if name not in tools:
            return {"error": f"unknown tool {name!r}"}
        try:
            return tools[name](**arguments)
        except TypeError as exc:  # wrong or missing arguments from the model
            return {"error": f"bad arguments for {name}: {exc}"}
