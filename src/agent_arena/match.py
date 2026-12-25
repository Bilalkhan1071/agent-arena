"""Play a match, record it, and check a recording against the engine.

A log is a list of JSON records: one header, then decisions and the events they caused. It holds
no timestamps, so equal inputs give byte-identical logs.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .bots import Agent
from .engine import SEATS, Deal, GameState, deal, new_game, observe, pending_seats, step, validate
from .model import (
    Action,
    GameConfig,
    IllegalAction,
    Pass,
    Turn,
    action_from_json,
    action_to_json,
    bundle_to_json,
)

LOG_VERSION = 3
Record = dict[str, Any]


class ReplayMismatch(ValueError):
    """A log does not match what the engine produces from its seed and actions."""


def play(
    agents: Sequence[Agent],
    ids: Sequence[str],
    seed: int,
    config: GameConfig | None = None,
    names: Sequence[str] | None = None,
) -> list[Record]:
    """Play one match. `ids` identify the agents in results; `names` are for display."""
    names = names or ids
    if not len(agents) == len(ids) == len(names) == SEATS:
        raise ValueError(f"a match needs exactly {SEATS} agents")
    config = config or GameConfig()
    start = deal(seed, config)
    state = new_game(start, config)
    players = [{"id": i, "name": name} for i, name in zip(ids, names, strict=True)]
    log = [_header(seed, config, start, players)]

    while seats := pending_seats(state):
        actions = {}
        for seat in seats:
            choice = agents[seat].act(observe(state, seat))
            turn = choice if isinstance(choice, Turn) else Turn(choice)
            action, rejected = turn.action, turn.rejected
            try:
                validate(state, seat, action)
            except IllegalAction as error:
                rejected = {"action": action_to_json(action), "reason": str(error)}
                action = Pass()
            actions[seat] = action
            log.append(_decision(state, seat, action, rejected, turn.llm))
        state, events = step(state, actions)
        log.extend({"record": "event", **event.to_json()} for event in events)
    return log


def verify(log: Sequence[Record]) -> None:
    """Re-run the recorded actions and require identical events. Calls no agents."""
    try:
        _verify(log)
    except ReplayMismatch:
        raise
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise ReplayMismatch(f"log is malformed: {error!r}") from error


def _verify(log: Sequence[Record]) -> None:
    header, body = log[0], list(log[1:])
    if header.get("version") != LOG_VERSION:
        raise ReplayMismatch(f"unsupported log version: {header.get('version')}")
    config = GameConfig.from_json(header["config"])
    start = deal(header["seed"], config)
    if header != _header(header["seed"], config, start, header["agents"]):
        raise ReplayMismatch("header does not match its seed")

    state = new_game(start, config)
    position = 0
    while seats := pending_seats(state):
        actions = {}
        for seat in seats:
            record = body[position]
            action = action_from_json(record["action"])
            if record != _decision(state, seat, action, record["rejected"], record["llm"]):
                raise ReplayMismatch(f"unexpected decision at record {position + 2}")
            actions[seat] = action
            position += 1
        state, events = step(state, actions)
        for event in events:
            if body[position] != {"record": "event", **event.to_json()}:
                raise ReplayMismatch(f"different event at record {position + 2}")
            position += 1
    if position != len(body):
        raise ReplayMismatch("log continues after the game ended")


def _header(seed: int, config: GameConfig, start: Deal, players: Sequence[Record]) -> Record:
    return {
        "record": "match",
        "version": LOG_VERSION,
        "seed": seed,
        "agents": list(players),
        "config": config.to_json(),
        "holdings": [bundle_to_json(h) for h in start.holdings],
        "values": [bundle_to_json(v) for v in start.values],
    }


def _decision(
    state: GameState, seat: int, action: Action, rejected: Record | None, llm: Record | None
) -> Record:
    return {
        "record": "decision",
        "round": state.round,
        "phase": str(state.phase),
        "seat": seat,
        "action": action_to_json(action),
        "rejected": rejected,
        "llm": llm,
    }


def write_log(log: Sequence[Record], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(record) + "\n" for record in log), encoding="utf-8")


def read_log(path: Path) -> list[Record]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
