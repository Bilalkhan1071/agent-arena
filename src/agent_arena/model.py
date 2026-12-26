"""Game vocabulary: configuration, actions, and their strict JSON form. No game logic."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from enum import StrEnum
from typing import Any

GOODS = ("ore", "silk", "spice", "salt")
SEATS = 4

# Units of each good, in GOODS order.
Bundle = tuple[int, ...]


class IllegalAction(ValueError):
    """The action is malformed or breaks a rule. The message is safe to show its author."""


class Phase(StrEnum):
    TALK = "talk"
    PROPOSE = "propose"
    RESPOND = "respond"
    DONE = "done"


@dataclass(frozen=True)
class GameConfig:
    rounds: int = 6
    units_per_good: int = 8
    unit_values: tuple[int, ...] = (4, 3, 1, 0)
    want_threshold: int = 3
    contract_size: int = 5
    contract_bonus: int = 10
    max_message_length: int = 240

    def to_json(self) -> dict[str, Any]:
        return {**asdict(self), "unit_values": list(self.unit_values)}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> GameConfig:
        return cls(**{**data, "unit_values": tuple(data["unit_values"])})


@dataclass(frozen=True)
class HoldsClaim:
    good: str
    comparison: str  # "at_least" or "at_most"
    count: int


@dataclass(frozen=True)
class WantsClaim:
    good: str
    wanted: bool


Claim = HoldsClaim | WantsClaim


@dataclass(frozen=True)
class Talk:
    text: str = ""
    claim: Claim | None = None


@dataclass(frozen=True)
class Propose:
    to: int
    give: Bundle
    want: Bundle


@dataclass(frozen=True)
class Respond:
    accept: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pass:
    pass


Action = Talk | Propose | Respond | Pass


@dataclass(frozen=True)
class Turn:
    """An action plus notes for the log, from agents that have something to report."""

    action: Action
    rejected: dict[str, Any] | None = None  # why the agent lost its turn
    llm: dict[str, Any] | None = None  # calls, tokens, cost and failures behind the action


def bundle(**units: int) -> Bundle:
    """bundle(ore=2) -> (2, 0, 0, 0)"""
    if unknown := set(units) - set(GOODS):
        raise IllegalAction(f"unknown goods: {', '.join(sorted(unknown))}")
    return tuple(units.get(good, 0) for good in GOODS)


def bundle_to_json(units: Bundle) -> dict[str, int]:
    return {good: n for good, n in zip(GOODS, units, strict=True) if n}


def action_to_json(action: Action) -> dict[str, Any]:
    match action:
        case Pass():
            return {"type": "pass"}
        case Respond(accept):
            return {"type": "respond", "accept": list(accept)}
        case Propose(to, give, want):
            return {
                "type": "propose",
                "to": to,
                "give": bundle_to_json(give),
                "want": bundle_to_json(want),
            }
        case Talk(text, claim):
            return {"type": "talk", "text": text, "claim": claim_to_json(claim)}


def claim_to_json(claim: Claim | None) -> dict[str, Any] | None:
    match claim:
        case None:
            return None
        case HoldsClaim():
            return {"kind": "holds", **asdict(claim)}
        case WantsClaim():
            return {"kind": "wants", **asdict(claim)}


def action_from_json(data: Any) -> Action:
    """Parse untrusted JSON. Raises IllegalAction on anything unexpected."""
    data = _object(data, "action")
    match data.get("type"):
        case "pass":
            _keys(data, {"type"})
            return Pass()
        case "talk":
            _keys(data, {"type"}, {"text", "claim"})
            text = data.get("text", "")
            if not isinstance(text, str):
                raise IllegalAction("text must be a string")
            claim = data.get("claim")
            return Talk(text, None if claim is None else _claim(claim))
        case "propose":
            _keys(data, {"type", "to", "give", "want"})
            return Propose(
                _int(data["to"], "to"),
                bundle_from_json(data["give"]),
                bundle_from_json(data["want"]),
            )
        case "respond":
            _keys(data, {"type", "accept"})
            accept = data["accept"]
            if not isinstance(accept, list) or not all(isinstance(a, str) for a in accept):
                raise IllegalAction("accept must be a list of offer ids")
            return Respond(tuple(accept))
        case other:
            raise IllegalAction(f"unknown action type: {other!r}")


def bundle_from_json(data: Any) -> Bundle:
    """Parse untrusted JSON. Raises IllegalAction on anything unexpected."""
    data = _object(data, "goods")
    return bundle(**{str(good): _int(n, str(good)) for good, n in data.items()})


def _claim(data: Any) -> Claim:
    data = _object(data, "claim")
    if data.get("good") not in GOODS:
        raise IllegalAction(f"claim good must be one of {', '.join(GOODS)}")
    match data.get("kind"):
        case "holds":
            _keys(data, {"kind", "good", "comparison", "count"})
            if data["comparison"] not in ("at_least", "at_most"):
                raise IllegalAction("comparison must be at_least or at_most")
            return HoldsClaim(data["good"], data["comparison"], _int(data["count"], "count"))
        case "wants":
            _keys(data, {"kind", "good", "wanted"})
            if not isinstance(data["wanted"], bool):
                raise IllegalAction("wanted must be true or false")
            return WantsClaim(data["good"], data["wanted"])
        case other:
            raise IllegalAction(f"unknown claim kind: {other!r}")


def _object(data: Any, name: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise IllegalAction(f"{name} must be an object")
    return data


def _keys(data: dict[str, Any], required: set[str], optional: frozenset | set = frozenset()):
    if missing := required - data.keys():
        raise IllegalAction(f"missing fields: {', '.join(sorted(missing))}")
    if extra := data.keys() - required - optional:
        raise IllegalAction(f"unexpected fields: {', '.join(sorted(map(str, extra)))}")


def _int(value: Any, name: str) -> int:
    if type(value) is not int:  # bool is a subclass of int
        raise IllegalAction(f"{name} must be a whole number")
    return value
