import json

import pytest
from mcp import Client

from ops_assistant.mcp_server import build_server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def test_lists_both_tools(toolbox):
    async with Client(build_server(toolbox)) as client:
        tools = await client.list_tools()
    assert {t.name for t in tools.tools} == {"search_runbooks", "summarize_logs"}


async def test_search_tool_over_mcp(toolbox, runbooks):
    async with Client(build_server(toolbox)) as client:
        result = await client.call_tool("search_runbooks", {"query": "lambda rate exceeded"})
    payload = result.structured_content or json.loads(result.content[0].text)
    assert payload["results"][0]["runbook"] == "lambda-throttling"


async def test_runbook_resource(toolbox, runbooks):
    async with Client(build_server(toolbox)) as client:
        resource = await client.read_resource("runbook://tls-certificate-expiry")
    assert "openssl s_client" in resource.contents[0].text
