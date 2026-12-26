"""A free stand-in for a real model, for testing the whole pipeline and forecasting cost.

A bot picks the moves. Some calls fail on purpose, in the ways real ones do. Token counts are
estimates, so costs from a rehearsal are forecasts, never results.
"""

from __future__ import annotations

import json
import random

from ..bots import make_bot
from ..model import GOODS, Phase, Propose, action_to_json
from .provider import Provider, Reply, Request, TransientError, Usage
from .tools import CALCULATOR, ToolCall

# Measured over 150 real Haiku 5.5 calls on 2026-12-25. The first counts everything the provider
# adds around our text. Tool use and other models have not been measured.
PROMPT_BYTES_PER_TOKEN = 2.1
THINKING_TOKENS = 480
REPLY_BYTES_PER_TOKEN = 3.5
FAILURE_RATE = 0.04  # for each kind of failure


class RehearsalProvider(Provider):
    def __init__(self, seed: int, seat: int):
        self._bot = make_bot("skeptical", seed=seed, seat=seat)
        self._rng = random.Random(f"rehearsal:{seed}:{seat}")

    def complete(self, request: Request) -> Reply:
        roll = self._rng.random() / FAILURE_RATE
        if roll < 1:
            raise TransientError("timeout", billable=True)
        action = self._bot.act(request.observation)
        if request.tools and not request.rounds:
            return self._use_calculator(request, action)

        answer = {"aside": "Rehearsal only: no model was asked.", "action": action_to_json(action)}
        if "notes" in request.schema["properties"]:
            answer["notes"] = f"Rehearsal notes, round {request.observation.round}."
        text = json.dumps(answer)
        if roll < 2:
            text = text[: len(text) // 2]
        elif roll < 3 and request.observation.phase is Phase.PROPOSE:
            greedy = {"type": "propose", "to": request.observation.seat, "give": {}, "want": {}}
            text = json.dumps({**answer, "action": greedy})
        problem = "no usable reply (refusal)" if 3 <= roll < 4 else None
        return Reply(text, _usage(request, text), problem=problem)

    def _use_calculator(self, request: Request, action) -> Reply:
        nothing = (0,) * len(GOODS)
        give, get = nothing, nothing
        if isinstance(action, Propose):
            give, get = action.give, action.want
        trade = {
            "you_give": dict(zip(GOODS, give, strict=True)),
            "you_get": dict(zip(GOODS, get, strict=True)),
        }
        arguments = {"trades": [trade] * 3}
        call = ToolCall("rehearsal", CALCULATOR["name"], arguments)
        return Reply("", _usage(request, json.dumps(arguments)), tool_calls=(call,))


def _usage(request: Request, text: str) -> Usage:
    prompt = f"{request.system}{request.prompt}{request.schema}{request.tools or ''}"
    prompt += "".join(str(earlier.results) for earlier in request.rounds)
    replayed = sum(earlier.reply.usage.output for earlier in request.rounds)
    return Usage(
        input=round(len(prompt.encode()) / PROMPT_BYTES_PER_TOKEN) + replayed,
        output=THINKING_TOKENS + round(len(text) / REPLY_BYTES_PER_TOKEN),
    )
