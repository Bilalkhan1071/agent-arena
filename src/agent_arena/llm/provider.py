"""What an LLM player needs from a model provider, and what each model costs."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from ..engine import Observation
from .tools import ToolCall


@dataclass(frozen=True)
class Usage:
    """Token counts. The three input counts do not overlap."""

    input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0


@dataclass(frozen=True)
class Model:
    """Dollar prices per million tokens."""

    name: str
    input: float
    cache_write: float
    cache_read: float
    output: float

    def cost(self, usage: Usage) -> float:
        return (
            usage.input * self.input
            + usage.cache_write * self.cache_write
            + usage.cache_read * self.cache_read
            + usage.output * self.output
        ) / 1_000_000


# From https://platform.claude.com/docs/en/about-claude/pricing, read on 2026-12-25.
# Haiku's price is for prompts up to 100,000 tokens; MAX_PROMPT_BYTES keeps us well under that.
MODELS = {
    "claude-haiku-5-5": Model("Haiku", 0.10, 0.125, 0.01, 0.50),
    "claude-sonnet-5-6": Model("Sonnet", 2.00, 2.50, 0.10, 10.00),
    "claude-opus-5-6": Model("Opus", 4.00, 5.00, 0.20, 20.00),
}
MAX_PROMPT_BYTES = 60_000
OVERHEAD_TOKENS = 2_000  # what a provider may add around our text, such as schema instructions


@dataclass(frozen=True)
class ToolRound:
    """One earlier step of the same turn: the model asked for tools, and we answered."""

    reply: Reply
    results: tuple[tuple[str, bool], ...]  # text and is_error, one per tool call


@dataclass(frozen=True)
class Request:
    system: str
    prompt: str
    schema: dict[str, Any]
    max_tokens: int
    # For offline stand-ins only. A real provider must send nothing but the fields above.
    observation: Observation
    tools: tuple[dict[str, Any], ...] = ()
    rounds: tuple[ToolRound, ...] = ()
    may_use_tools: bool = True  # False asks for the final answer now


@dataclass(frozen=True)
class Reply:
    text: str
    usage: Usage
    problem: str | None = None  # why the text is unusable, such as a refusal
    tool_calls: tuple[ToolCall, ...] = ()  # if any, the turn is not finished
    raw: Any = None  # the provider's own form of the reply, to send back unchanged


class TransientError(Exception):
    """Worth another try. `billable` means we may have been charged without seeing a reply."""

    def __init__(self, reason: str, *, billable: bool, retry_after: float | None = None):
        super().__init__(reason)
        self.reason = reason
        self.billable = billable
        self.retry_after = retry_after


class FatalError(Exception):
    """Trying again cannot help: bad credentials, unknown model, malformed request."""


class Provider(Protocol):
    def complete(self, request: Request) -> Reply: ...


def worst_case_cost(model: Model, request: Request) -> float:
    """An upper bound, since a token is never shorter than one byte."""
    size = len(f"{request.system}{request.prompt}{request.schema}{request.tools}".encode())
    for earlier in request.rounds:
        size += earlier.reply.usage.output + len(str(earlier.results).encode())
    if size > MAX_PROMPT_BYTES:
        raise FatalError(f"prompt is {size} bytes; the limit is {MAX_PROMPT_BYTES}")
    return model.cost(Usage(cache_write=size + OVERHEAD_TOKENS, output=request.max_tokens))
