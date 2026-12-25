"""Every kind of player, by the id used on the command line and in logs."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .bots import BOTS, CHARACTERS, Agent, make_bot
from .llm.agent import LLMAgent
from .llm.anthropic_provider import AnthropicProvider
from .llm.budget import Budget, RunStopped
from .llm.provider import MODELS, FatalError, Provider
from .llm.rehearsal import RehearsalProvider

REHEARSAL = "rehearsal:"
AGENTS = (*BOTS, *MODELS, *(REHEARSAL + model for model in MODELS))


def is_llm(agent: str) -> bool:
    return agent not in BOTS


def is_paid(agent: str) -> bool:
    return agent in MODELS


@dataclass
class LLMRun:
    """What the LLM players of one run share."""

    budget: Budget
    _providers: dict[str, Provider] = field(default_factory=dict)

    def connect(self, agents: Sequence[str]) -> None:
        """Set up real providers before any match starts, so bad setup fails early."""
        for model in {agent for agent in agents if is_paid(agent)}:
            try:
                self._providers[model] = AnthropicProvider(model)
            except FatalError as error:
                raise RunStopped(str(error)) from error

    def make(self, agent: str, *, seed: int, seat: int) -> Agent:
        model = agent.removeprefix(REHEARSAL)
        if is_paid(agent):
            return LLMAgent(agent, MODELS[model], self._providers[model], self.budget)
        provider = RehearsalProvider(seed, seat)
        return LLMAgent(agent, MODELS[model], provider, self.budget, sleep=lambda _: None)


def make_agent(agent: str, *, seed: int, seat: int, llm: LLMRun | None = None) -> Agent:
    if not is_llm(agent):
        return make_bot(agent, seed=seed, seat=seat)
    if llm is None:
        raise ValueError(f"{agent} needs a budget")
    return llm.make(agent, seed=seed, seat=seat)


def display_names(agents: Sequence[str]) -> list[str]:
    """Names by seat. Repeats are numbered: Juniper, Juniper II, Juniper III."""
    numerals = ("", " II", " III", " IV")
    return [
        _name(agent) + numerals[agents[:seat].count(agent)] for seat, agent in enumerate(agents)
    ]


def _name(agent: str) -> str:
    if agent in CHARACTERS:
        return CHARACTERS[agent].name
    name = MODELS[agent.removeprefix(REHEARSAL)].name
    return f"{name} (rehearsal)" if agent.startswith(REHEARSAL) else name
