"""Claude, through the official SDK. The only file that knows a real provider exists."""

from __future__ import annotations

from typing import Any

from .provider import FatalError, Provider, Reply, Request, TransientError, Usage
from .tools import ToolCall

TIMEOUT_SECONDS = 60.0


class AnthropicProvider(Provider):
    def __init__(self, model: str, client: Any = None):
        try:
            import anthropic
        except ImportError as error:
            raise FatalError('install the SDK first: pip install -e ".[llm]"') from error
        self._sdk = anthropic
        self._model = model
        try:
            # The SDK's own retries are off: they would not count towards our call limit.
            self._client = client or anthropic.Anthropic(max_retries=0, timeout=TIMEOUT_SECONDS)
        except anthropic.AnthropicError as error:
            raise FatalError(str(error)) from error

    def complete(self, request: Request) -> Reply:
        sdk = self._sdk
        options = {}
        if request.tools:
            choice = {"type": "auto" if request.may_use_tools else "none"}
            options = {"tools": list(request.tools), "tool_choice": choice}
        try:
            # No `fallbacks`: another model answering would corrupt the benchmark.
            response = self._client.messages.create(
                model=self._model,
                max_tokens=request.max_tokens,
                system=[
                    {
                        "type": "text",
                        "text": request.system,
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                messages=_messages(request),
                output_config={
                    "effort": "medium",
                    "format": {"type": "json_schema", "schema": request.schema},
                },
                **options,
            )
        except sdk.APITimeoutError as error:
            raise TransientError("timeout", billable=True) from error
        except sdk.APIConnectionError as error:
            raise TransientError("connection failed", billable=True) from error
        except sdk.RateLimitError as error:
            retry_after = _seconds(error.response.headers.get("retry-after"))
            raise TransientError("rate limited", billable=False, retry_after=retry_after) from error
        except sdk.APIStatusError as error:
            if error.status_code >= 500:
                reason = f"server error {error.status_code}"
                raise TransientError(reason, billable=False) from error
            raise FatalError(f"{error.status_code}: {error.message}") from error
        except TypeError as error:  # how the SDK reports missing credentials, before sending
            raise FatalError(
                "no API key found; set ANTHROPIC_API_KEY (see .env.example)"
            ) from error
        except sdk.AnthropicError as error:
            raise FatalError(str(error)) from error

        usage = Usage(
            input=response.usage.input_tokens,
            cache_write=response.usage.cache_creation_input_tokens or 0,
            cache_read=response.usage.cache_read_input_tokens or 0,
            output=response.usage.output_tokens,
        )
        if response.stop_reason == "tool_use":
            calls = tuple(
                ToolCall(block.id, block.name, block.input)
                for block in response.content
                if block.type == "tool_use"
            )
            return Reply("", usage, tool_calls=calls, raw=response.content)
        if response.stop_reason != "end_turn":
            return Reply("", usage, problem=f"no usable reply ({response.stop_reason})")
        texts = [block.text for block in response.content if block.type == "text"]
        return Reply(texts[-1] if texts else "", usage)


def _messages(request: Request) -> list[dict[str, Any]]:
    messages = [{"role": "user", "content": request.prompt}]
    for earlier in request.rounds:
        results = [
            {"type": "tool_result", "tool_use_id": call.id, "content": text, "is_error": is_error}
            for call, (text, is_error) in zip(
                earlier.reply.tool_calls, earlier.results, strict=True
            )
        ]
        messages.append({"role": "assistant", "content": earlier.reply.raw})
        messages.append({"role": "user", "content": results})
    return messages


def _seconds(header: str | None) -> float | None:
    try:
        return float(header) if header else None
    except ValueError:
        return None
