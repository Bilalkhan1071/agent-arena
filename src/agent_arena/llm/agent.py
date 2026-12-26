"""An LLM as a trader: ask, let it use its tools, check, retry, and give up gracefully."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from ..engine import Observation, check_action, claim_is_true
from ..model import Action, IllegalAction, Pass, Phase, Talk, Turn, action_from_json
from .budget import Budget
from .prompts import (
    ASIDE_LENGTH,
    CALC,
    HONEST,
    NOTES,
    NOTES_LENGTH,
    reply_schema,
    system_prompt,
    turn_prompt,
)
from .provider import (
    FatalError,
    Model,
    Provider,
    Reply,
    Request,
    ToolRound,
    TransientError,
    worst_case_cost,
)
from .tools import CALCULATOR, run_tool

ATTEMPTS = 3  # per decision, counting both failed calls and invalid replies
TOOL_ROUNDS = 2  # per attempt, before the model must answer
MAX_TOKENS = 4_000  # includes thinking
MAX_WAIT_SECONDS = 30.0


class LLMAgent:
    """Each turn is a fresh request holding everything the seat has seen, so nothing is lost.

    One agent plays one match: its notes last from turn to turn and are never shared.
    """

    def __init__(
        self,
        agent_id: str,
        model: Model,
        provider: Provider,
        budget: Budget,
        features: frozenset[str] = frozenset(),
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._id = agent_id
        self._model = model
        self._provider = provider
        self._budget = budget
        self._features = features
        self._sleep = sleep
        self._notes = "" if NOTES in features else None

    def act(self, obs: Observation) -> Turn:
        report: dict[str, Any] = {
            "model": self._id,
            "calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_usd": 0.0,
            "invalid": [],
            "failures": [],
            "tools": [],
            "aside": "",
            "notes": self._notes,
        }
        prompt = turn_prompt(obs, self._notes)
        problem = ""

        for attempt in range(ATTEMPTS):
            try:
                text = self._answer(obs, prompt + _feedback(problem), report)
            except TransientError as error:
                report["failures"].append(error.reason)
                if attempt + 1 < ATTEMPTS:
                    self._sleep(min(error.retry_after or 2.0**attempt, MAX_WAIT_SECONDS))
                continue
            try:
                data = _parse(text)
                action = action_from_json(data["action"])
                self._check(obs, action)
            except IllegalAction as error:
                problem = str(error)
                report["invalid"].append(problem)
                continue
            report["aside"] = _text(data.get("aside"), ASIDE_LENGTH)
            if self._notes is not None:
                report["notes"] = self._notes = _text(data.get("notes"), NOTES_LENGTH)
            return Turn(action, llm=report)

        reason = problem or f"no reply: {report['failures'][-1]}"
        return Turn(Pass(), rejected={"action": None, "reason": reason}, llm=report)

    def _check(self, obs: Observation, action: Action) -> None:
        check_action(obs, action)
        if HONEST in self._features and isinstance(action, Talk) and action.claim:
            if not claim_is_true(action.claim, obs.holdings, obs.values, obs.config):
                raise IllegalAction("your claim is false, and yours must be true")

    def _answer(self, obs: Observation, prompt: str, report: dict[str, Any]) -> str:
        """Ask for a move, running any tools the model calls first."""
        # The calculator is about trades, so there is nothing to check while talking.
        tools = (CALCULATOR,) if CALC in self._features and obs.phase is not Phase.TALK else ()
        rounds: tuple[ToolRound, ...] = ()
        while True:
            request = Request(
                system=system_prompt(obs.config, self._features),
                prompt=prompt,
                schema=reply_schema(obs.phase, self._features),
                max_tokens=MAX_TOKENS,
                observation=obs,
                tools=tools,
                rounds=rounds,
                may_use_tools=len(rounds) < TOOL_ROUNDS,
            )
            reply = self._call(request, report)
            if not reply.tool_calls:
                return reply.text
            if not request.may_use_tools:
                raise TransientError("kept calling tools", billable=True)
            results = tuple(run_tool(obs, call) for call in reply.tool_calls)
            for call, (result, is_error) in zip(reply.tool_calls, results, strict=True):
                report["tools"].append({"name": call.name, "error": result if is_error else None})
            rounds += (ToolRound(reply, results),)

    def _call(self, request: Request, report: dict[str, Any]) -> Reply:
        """Make one call within budget, recording what it used."""
        try:
            worst = worst_case_cost(self._model, request)
        except FatalError as error:
            raise self._budget.stop(str(error)) from error
        self._budget.reserve(worst)
        report["calls"] += 1
        cost, failed = worst, True  # assume the worst unless we learn otherwise
        try:
            reply = self._provider.complete(request)
            usage = reply.usage
            cost, failed = self._model.cost(usage), False
            report["input_tokens"] += usage.input + usage.cache_write + usage.cache_read
            report["output_tokens"] += usage.output
        except TransientError as error:
            cost = worst if error.billable else 0.0
            raise
        except FatalError as error:
            cost = 0.0
            raise self._budget.stop(str(error)) from error
        finally:
            self._budget.settle(worst, cost, failed=failed)
            report["cost_usd"] += cost
        if reply.problem:
            raise TransientError(reply.problem, billable=True)
        return reply


def _feedback(problem: str) -> str:
    if not problem:
        return ""
    return f"\n\nYour previous reply was refused: {problem}. Reply again with a legal move."


def _parse(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise IllegalAction("the reply was not valid JSON") from error
    if not isinstance(data, dict) or "action" not in data:
        raise IllegalAction('the reply had no "action"')
    return data


def _text(value: Any, limit: int) -> str:
    return str(value or "")[:limit]
