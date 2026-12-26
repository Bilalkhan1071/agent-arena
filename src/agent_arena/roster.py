"""Every kind of player, by the id used on the command line and in logs.

trusting                         a bot
claude-haiku-5-5                 a real model
claude-haiku-5-5+calc+notes      the same model with extra abilities
rehearsal:claude-haiku-5-5       a free stand-in for that model
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from .bots import BOTS, CHARACTERS, Agent, make_bot
from .llm.agent import LLMAgent
from .llm.anthropic_provider import AnthropicProvider
from .llm.budget import Budget, RunStopped
from .llm.prompts import BLUFF, FEATURES, HONEST
from .llm.provider import MODELS, FatalError, Provider
from .llm.rehearsal import RehearsalProvider

REHEARSAL = "rehearsal:"
HELP = (
    f"a bot ({', '.join(BOTS)}) or a model ({', '.join(MODELS)}). Models can take extras, as in "
    f"MODEL+calc+notes (from: {', '.join(FEATURES)}), and a '{REHEARSAL}' prefix for a free "
    "stand-in"
)


@dataclass(frozen=True)
class LLMSpec:
    model: str
    features: frozenset[str]
    rehearsal: bool

    def __str__(self) -> str:
        prefix = REHEARSAL if self.rehearsal else ""
        return "+".join([prefix + self.model, *sorted(self.features)])


def parse_llm(agent: str) -> LLMSpec:
    """Raises ValueError unless `agent` names a known model with known extras."""
    model, *features = agent.removeprefix(REHEARSAL).split("+")
    if model not in MODELS or len(set(features)) != len(features) or set(features) - set(FEATURES):
        raise ValueError(f"unknown agent {agent!r}: use {HELP}")
    if {BLUFF, HONEST} <= set(features):
        raise ValueError(f"{agent!r} cannot both bluff and be honest")
    return LLMSpec(model, frozenset(features), agent.startswith(REHEARSAL))


def normalize(agent: str) -> str:
    """The one spelling of an agent's id, so extras in any order mean the same agent."""
    return agent if agent in BOTS else str(parse_llm(agent))


def is_llm(agent: str) -> bool:
    return agent not in BOTS


def is_paid(agent: str) -> bool:
    return is_llm(agent) and not parse_llm(agent).rehearsal


@dataclass
class LLMRun:
    """What the LLM players of one run share."""

    budget: Budget
    _providers: dict[str, Provider] = field(default_factory=dict)

    def connect(self, agents: Sequence[str]) -> None:
        """Set up real providers before any match starts, so bad setup fails early."""
        for model in {parse_llm(agent).model for agent in agents if is_paid(agent)}:
            try:
                self._providers[model] = AnthropicProvider(model)
            except FatalError as error:
                raise RunStopped(str(error)) from error

    def make(self, agent: str, *, seed: int, seat: int) -> Agent:
        spec = parse_llm(agent)
        model = MODELS[spec.model]
        if spec.rehearsal:
            provider = RehearsalProvider(seed, seat)
            return LLMAgent(
                agent, model, provider, self.budget, spec.features, sleep=lambda _: None
            )
        return LLMAgent(agent, model, self._providers[spec.model], self.budget, spec.features)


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
    spec = parse_llm(agent)
    extras = "".join(f" +{feature}" for feature in sorted(spec.features))
    return MODELS[spec.model].name + extras + (" (rehearsal)" if spec.rehearsal else "")
