"""MCP server exposing the same two tools, plus each runbook as a resource.

    python -m ops_assistant.mcp_server          # stdio, for Claude Desktop or Cursor
    python -m ops_assistant.mcp_server --http   # Streamable HTTP on port 8001

Built with the official MCP Python SDK (v2, where FastMCP is called MCPServer).
"""

import argparse

from mcp.server.mcpserver import MCPServer
from sqlalchemy import select

from .config import get_settings
from .db import get_sessionmaker
from .embeddings import get_embedder
from .models import Runbook
from .tools import ToolBox


def build_server(toolbox: ToolBox | None = None) -> MCPServer:
    settings = get_settings()
    toolbox = toolbox or ToolBox(get_sessionmaker(), get_embedder(settings), settings)
    server = MCPServer(
        "ops-assistant",
        instructions="Search on-call runbooks and summarize CSV log files.",
    )

    @server.tool()
    def search_runbooks(query: str, k: int = 3) -> dict:
        """Search the team's runbooks for steps that match a problem or error message."""
        return toolbox.search_runbooks(query, k)

    @server.tool()
    def summarize_logs(path: str) -> dict:
        """Summarize a CSV log file from the logs folder: counts by level, error rate, top errors."""
        return toolbox.summarize_logs(path)

    @server.resource("runbook://{slug}", mime_type="text/markdown")
    def runbook(slug: str) -> str:
        """The full markdown of one runbook."""
        with toolbox.session_factory() as session:
            content = session.scalar(select(Runbook.content).where(Runbook.slug == slug))
        if content is None:
            raise ValueError(f"no runbook called {slug!r}")
        return content

    return server


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--http", action="store_true", help="serve Streamable HTTP instead of stdio")
    parser.add_argument("--host", default="127.0.0.1", help="use 0.0.0.0 only behind auth")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    server = build_server()
    if args.http:
        server.run("streamable-http", host=args.host, port=args.port)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
