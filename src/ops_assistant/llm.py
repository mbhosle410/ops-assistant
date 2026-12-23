"""Model clients.

Both clients take OpenAI-style chat messages and tool specs and return an
LLMReply. That keeps the agent loop the same whichever one is used.

- OpenAICompatibleLLM: OpenAI, or any server with the same API (Ollama, vLLM).
- OfflineLLM: a small rule-based planner. No network, same answer every time,
  so the API, tests and demos work without a key.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from .config import Settings, get_settings


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMReply:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLM(Protocol):
    name: str

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...


class OpenAICompatibleLLM:
    name = "openai"

    def __init__(self, settings: Settings):
        from openai import OpenAI  # optional dependency

        self.client = OpenAI(
            api_key=settings.openai_api_key, base_url=settings.llm_base_url or None, timeout=30
        )
        self.model = settings.llm_model

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        response = self.client.chat.completions.create(
            model=self.model, messages=messages, tools=tools, temperature=0
        )
        message = response.choices[0].message
        calls = [
            ToolCall(c.id, c.function.name, json.loads(c.function.arguments or "{}"))
            for c in message.tool_calls or []
        ]
        return LLMReply(message.content, calls)


CSV_PATH = re.compile(r"[\w./-]+\.csv\b")


class OfflineLLM:
    """Plans like a simple agent would:

    1. A question that names a .csv file -> summarize_logs.
    2. If that log has errors -> search_runbooks for the top error.
    3. Any other question -> search_runbooks for the question.
    4. Then answer from the tool results.
    """

    name = "offline"

    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply:
        last_user = max(i for i, m in enumerate(messages) if m["role"] == "user")
        question = messages[last_user]["content"]
        results = self._tool_results_since(messages, last_user)

        if not results:
            path = CSV_PATH.search(question)
            if path:
                return self._call("summarize_logs", {"path": path.group(0)}, step=1)
            return self._call("search_runbooks", {"query": question}, step=1)

        summary = results.get("summarize_logs")
        if summary and "search_runbooks" not in results and summary.get("top_errors"):
            top_error = summary["top_errors"][0]["message"]
            return self._call("search_runbooks", {"query": top_error}, step=2)

        return LLMReply(self._answer(results))

    @staticmethod
    def _call(name: str, arguments: dict, step: int) -> LLMReply:
        return LLMReply(None, [ToolCall(f"call_{step}", name, arguments)])

    @staticmethod
    def _tool_results_since(messages: list[dict], index: int) -> dict[str, dict]:
        names = {}
        results: dict[str, dict] = {}
        for message in messages[index + 1 :]:
            for call in message.get("tool_calls") or []:
                names[call["id"]] = call["function"]["name"]
            if message["role"] == "tool":
                results[names[message["tool_call_id"]]] = json.loads(message["content"])
        return results

    @staticmethod
    def _answer(results: dict[str, dict]) -> str:
        parts: list[str] = []

        summary = results.get("summarize_logs")
        if summary and "error" in summary:
            parts.append(f"I couldn't read that log: {summary['error']}.")
        elif summary:
            line = (
                f"{summary['file']} has {summary['total_lines']} lines from {summary['from']} "
                f"to {summary['to']}. Error rate is {summary['error_rate']:.1%}"
            )
            if summary["errors_by_service"]:
                service = next(iter(summary["errors_by_service"]))
                line += f", mostly in {service}"
            parts.append(line + ".")
            if summary["top_errors"]:
                top = summary["top_errors"][0]
                parts.append(f"The most common error is \"{top['message']}\" ({top['count']} times).")

        search = results.get("search_runbooks")
        if search:
            hits = search.get("results", [])
            if hits:
                best = hits[0]["runbook"]
                # Show the matching parts of the best runbook in reading order.
                same = sorted((h for h in hits if h["runbook"] == best), key=lambda h: h["position"])
                text = "\n\n".join(h["text"] for h in same)
                if len(text) > 1200:
                    text = text[:1200].rsplit(" ", 1)[0] + " ..."
                parts.append(f"From the runbook \"{hits[0]['title']}\":\n\n{text}")
                others = sorted({h["title"] for h in hits if h["runbook"] != best})
                if others:
                    parts.append("Also related: " + "; ".join(others) + ".")
            else:
                parts.append("I couldn't find a runbook that covers this.")

        return "\n\n".join(parts) or "I don't have enough information to answer that."


def get_llm(settings: Settings | None = None) -> LLM:
    settings = settings or get_settings()
    if settings.llm_provider == "openai":
        return OpenAICompatibleLLM(settings)
    return OfflineLLM()
