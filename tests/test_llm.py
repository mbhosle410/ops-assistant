"""The OpenAI-compatible client, checked against a stub instead of the network."""

from types import SimpleNamespace

from ops_assistant.config import Settings
from ops_assistant.llm import OpenAICompatibleLLM


def fake_response(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def test_parses_tool_calls_and_text(monkeypatch):
    llm = OpenAICompatibleLLM(Settings(openai_api_key="test", llm_model="some-model"))
    sent = {}

    def create(**kwargs):
        sent.update(kwargs)
        call = SimpleNamespace(
            id="call_1",
            function=SimpleNamespace(name="search_runbooks", arguments='{"query": "cdn"}'),
        )
        return fake_response(tool_calls=[call])

    monkeypatch.setattr(llm.client.chat.completions, "create", create)
    reply = llm.complete([{"role": "user", "content": "hi"}], tools=[])
    assert sent["model"] == "some-model" and sent["temperature"] == 0
    assert (reply.tool_calls[0].name, reply.tool_calls[0].arguments) == ("search_runbooks", {"query": "cdn"})

    monkeypatch.setattr(llm.client.chat.completions, "create", lambda **_: fake_response("done"))
    assert llm.complete([], tools=[]).content == "done"
