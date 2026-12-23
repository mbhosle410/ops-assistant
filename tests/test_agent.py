from ops_assistant.agent import run_agent
from ops_assistant.llm import LLMReply, OfflineLLM, ToolCall


def test_runbook_question_uses_search(toolbox, runbooks):
    result = run_agent("How do I purge the CDN cache?", OfflineLLM(), toolbox)
    assert result.tool_calls == ["search_runbooks"]
    assert "create-invalidation" in result.answer
    assert result.sources[0]["runbook"] == "cdn-cache-purge"


def test_log_question_reads_logs_then_searches_for_top_error(toolbox, runbooks):
    result = run_agent("What went wrong in checkout.csv?", OfflineLLM(), toolbox)
    assert result.tool_calls == ["summarize_logs", "search_runbooks"]
    assert "MongoServerSelectionError" in result.answer
    assert result.sources[0]["runbook"] == "mongodb-timeouts"


def test_tool_errors_go_back_to_the_model(toolbox, runbooks):
    result = run_agent("summarize ../secrets.csv", OfflineLLM(), toolbox)
    assert "outside the logs folder" in result.answer


class LoopingLLM:
    """A model that never stops asking for tools."""

    name = "looping"

    def complete(self, messages, tools):
        return LLMReply(None, [ToolCall("c", "no_such_tool", {})])


def test_agent_stops_after_max_steps(toolbox):
    result = run_agent("anything", LoopingLLM(), toolbox, max_steps=3)
    assert result.steps == 3
    assert "stopped" in result.answer


def test_unknown_tool_returns_an_error(toolbox):
    assert "unknown tool" in toolbox.call("rm_rf", {})["error"]
    assert "bad arguments" in toolbox.call("search_runbooks", {"wrong": 1})["error"]
