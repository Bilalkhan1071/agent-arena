"""An LLM as a trader: ask, check, retry, and give up gracefully."""

from __future__ import annotations

import json
import time
from collections.abc import Callable

from ..engine import Observation, check_action
from ..model import Action, IllegalAction, Pass, Turn, action_from_json
from .budget import Budget
from .prompts import ASIDE_LENGTH, SCHEMAS, system_prompt, turn_prompt
from .provider import FatalError, Model, Provider, Request, TransientError, worst_case_cost

ATTEMPTS = 3  # per decision, counting both failed calls and invalid replies
MAX_TOKENS = 4_000  # includes thinking
MAX_WAIT_SECONDS = 30.0


class LLMAgent:
    """Each turn is a fresh request holding everything the seat has seen, so nothing is lost."""

    def __init__(
        self,
        model_id: str,
        model: Model,
        provider: Provider,
        budget: Budget,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self._model_id = model_id
        self._model = model
        self._provider = provider
        self._budget = budget
        self._sleep = sleep

    def act(self, obs: Observation) -> Turn:
        usage = {"model": self._model_id, "calls": 0, "input_tokens": 0, "output_tokens": 0}
        report = {**usage, "cost_usd": 0.0, "invalid": [], "failures": [], "aside": ""}
        prompt = turn_prompt(obs)
        problem = ""

        for attempt in range(ATTEMPTS):
            request = Request(
                system=system_prompt(obs.config),
                prompt=prompt + _feedback(problem),
                schema=SCHEMAS[obs.phase],
                max_tokens=MAX_TOKENS,
                observation=obs,
            )
            try:
                text = self._ask(request, report)
            except TransientError as error:
                report["failures"].append(error.reason)
                if attempt + 1 < ATTEMPTS:
                    self._sleep(min(error.retry_after or 2.0**attempt, MAX_WAIT_SECONDS))
                continue
            try:
                action, report["aside"] = _parse(text)
                check_action(obs, action)
                return Turn(action, llm=report)
            except IllegalAction as error:
                problem = str(error)
                report["invalid"].append(problem)

        reason = problem or f"no reply: {report['failures'][-1]}"
        return Turn(Pass(), rejected={"action": None, "reason": reason}, llm=report)

    def _ask(self, request: Request, report: dict) -> str:
        """Make one call within budget, recording what it used."""
        try:
            worst = worst_case_cost(self._model, request)
        except FatalError as error:
            raise self._budget.stop(str(error)) from error
        self._budget.reserve(worst)
        report["calls"] += 1
        cost = worst  # assume the worst unless we learn otherwise
        try:
            reply = self._provider.complete(request)
            usage = reply.usage
            cost = self._model.cost(usage)
            report["input_tokens"] += usage.input + usage.cache_write + usage.cache_read
            report["output_tokens"] += usage.output
        except TransientError as error:
            cost = worst if error.billable else 0.0
            raise
        except FatalError as error:
            cost = 0.0
            raise self._budget.stop(str(error)) from error
        finally:
            self._budget.settle(worst, cost)
            report["cost_usd"] += cost
        if reply.problem:
            raise TransientError(reply.problem, billable=True)
        return reply.text


def _feedback(problem: str) -> str:
    if not problem:
        return ""
    return f"\n\nYour previous reply was refused: {problem}. Reply again with a legal move."


def _parse(text: str) -> tuple[Action, str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise IllegalAction("the reply was not valid JSON") from error
    if not isinstance(data, dict) or "action" not in data:
        raise IllegalAction('the reply had no "action"')
    aside = data.get("aside")
    return action_from_json(data["action"]), str(aside or "")[:ASIDE_LENGTH]
