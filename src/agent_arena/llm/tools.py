"""The trade calculator: a tool that works only from what its own seat can see."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ..engine import Observation, score
from ..model import GOODS, IllegalAction, bundle_from_json, bundle_to_json

MAX_TRADES = 8


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    input: Any


_UNITS = {
    "type": "object",
    "properties": {good: {"type": "integer"} for good in GOODS},
    "required": list(GOODS),
    "additionalProperties": False,
}
CALCULATOR = {
    "name": "check_trades",
    "description": (
        "Work out exactly what possible trades would do for you: your new goods, your score if the "
        "game ended then, and how it changes, including the contract bonus. Each trade is checked "
        f"on its own from your current goods. Check up to {MAX_TRADES} trades in one call to "
        "compare them. It knows nothing about other traders."
    ),
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "trades": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"you_give": _UNITS, "you_get": _UNITS},
                    "required": ["you_give", "you_get"],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["trades"],
        "additionalProperties": False,
    },
}


def run_tool(obs: Observation, call: ToolCall) -> tuple[str, bool]:
    """Returns the result to show the model, and whether it is an error."""
    try:
        if call.name != CALCULATOR["name"]:
            raise IllegalAction(f"there is no tool called {call.name}")
        trades = call.input.get("trades") if isinstance(call.input, dict) else None
        if not isinstance(trades, list) or not 1 <= len(trades) <= MAX_TRADES:
            raise IllegalAction(f"trades must be a list of 1 to {MAX_TRADES}")
        return json.dumps([_check_trade(obs, trade) for trade in trades]), False
    except IllegalAction as error:
        return str(error), True


def _check_trade(obs: Observation, trade: Any) -> dict[str, Any]:
    if not isinstance(trade, dict) or set(trade) != {"you_give", "you_get"}:
        raise IllegalAction("each trade needs you_give and you_get")
    give, get = bundle_from_json(trade["you_give"]), bundle_from_json(trade["you_get"])
    if min(give + get) < 0:
        raise IllegalAction("amounts cannot be negative")
    asked = {"you_give": bundle_to_json(give), "you_get": bundle_to_json(get)}
    if any(held < out for held, out in zip(obs.holdings, give, strict=True)):
        return {**asked, "possible": False, "why": "you do not hold what you would give"}
    after = tuple(h - o + i for h, o, i in zip(obs.holdings, give, get, strict=True))
    if max(after) > obs.config.units_per_good:
        return {**asked, "possible": False, "why": "there are not that many units in the game"}
    now, then = (score(held, obs.values, obs.config) for held in (obs.holdings, after))
    favourite = obs.values.index(max(obs.values))
    return {
        **asked,
        "possible": True,
        "goods_after": bundle_to_json(after),
        "score_after": then,
        "score_change": then - now,
        "contract_filled_after": after[favourite] >= obs.config.contract_size,
    }
