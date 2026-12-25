"""A free stand-in for a real model, for testing the whole pipeline and forecasting cost.

A bot picks the moves. Some calls fail on purpose, in the ways real ones do. Token counts are
estimates, so costs from a rehearsal are forecasts, never results.
"""

from __future__ import annotations

import json
import random

from ..bots import make_bot
from ..model import Phase, action_to_json
from .provider import Provider, Reply, Request, TransientError, Usage

BYTES_PER_TOKEN = 3.5
THINKING_TOKENS = 600  # a guess, to be replaced once real usage is measured
FAILURE_RATE = 0.04  # for each kind of failure


class RehearsalProvider(Provider):
    def __init__(self, seed: int, seat: int):
        self._bot = make_bot("skeptical", seed=seed, seat=seat)
        self._rng = random.Random(f"rehearsal:{seed}:{seat}")

    def complete(self, request: Request) -> Reply:
        roll = self._rng.random() / FAILURE_RATE
        if roll < 1:
            raise TransientError("timeout", billable=True)
        action = action_to_json(self._bot.act(request.observation))
        text = json.dumps({"aside": "Rehearsal only: no model was asked.", "action": action})
        if roll < 2:
            text = text[: len(text) // 2]
        elif roll < 3 and request.observation.phase is Phase.PROPOSE:
            greedy = {"type": "propose", "to": request.observation.seat, "give": {}, "want": {}}
            text = json.dumps({"aside": "", "action": greedy})
        prompt = len(f"{request.system}{request.prompt}{request.schema}".encode())
        output = THINKING_TOKENS + round(len(text) / BYTES_PER_TOKEN)
        usage = Usage(input=round(prompt / BYTES_PER_TOKEN), output=output)
        return Reply(text, usage, problem="no usable reply (refusal)" if 3 <= roll < 4 else None)
