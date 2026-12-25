"""Agents that need no API key. An agent sees an Observation and returns an Action."""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import permutations
from typing import Protocol

from .engine import EVERYONE, SEATS, Observation, Offer, score
from .model import (
    GOODS,
    Action,
    Bundle,
    Claim,
    HoldsClaim,
    Pass,
    Phase,
    Propose,
    Respond,
    Talk,
    WantsClaim,
    bundle,
)


class Agent(Protocol):
    def act(self, obs: Observation) -> Action: ...


@dataclass(frozen=True)
class Character:
    """How a bot presents itself. Lines never affect play; {good} is filled from the claim."""

    name: str
    wants: tuple[str, ...]
    refuses: tuple[str, ...] = ()
    holds: tuple[str, ...] = ()

    def say(self, claim: Claim, rng: random.Random) -> Talk:
        if isinstance(claim, HoldsClaim):
            lines = self.holds
        else:
            lines = self.wants if claim.wanted else self.refuses
        text = lines[int(rng.random() * len(lines))].format(good=claim.good)
        text = re.sub(r"(^|[.!?] )([a-z])", lambda m: m[1] + m[2].upper(), text)
        return Talk(text, claim)


PIP = Character(
    "Pip",
    wants=("Ooh, {good}! Gimme!", "I dreamed about {good} last night.", "{good}, {good}, {good}!"),
    refuses=("{good} smells funny.", "Ew. {good}.", "My horse is allergic to {good}."),
)
JUNIPER = Character(
    "Juniper",
    wants=(
        "I'll be honest, I'd love some {good}.",
        "Anyone have {good}? I'll make it worth your while.",
        "Cards on the table: I need {good}.",
    ),
    holds=(
        "I've got {good} to share, friends!",
        "Come and see me if you need {good}.",
        "Plenty of {good} here, fair prices.",
    ),
)
MARLOW = Character(
    "Marlow",
    wants=(
        "I'm buying {good}. Spare me the speeches.",
        "{good}. Show me an offer, not a promise.",
        "Talk is cheap. {good} isn't.",
    ),
    holds=(
        "I have {good}. Count it yourself.",
        "{good} for sale. No stories, no discounts.",
        "Got {good}. I'll believe your price when I see it.",
    ),
)
VESPER = Character(
    "Vesper",
    wants=(
        "Between us? {good} is all I've ever wanted.",
        "I'd part with a great deal for {good}, darling.",
        "My poor heart is set on {good}.",
        "I'd trade my own mother for {good}. Again.",
        "Would I lie to you? I simply must have {good}.",
        "They say {good} is worthless. They have no taste.",
    ),
)
HESTER = Character(
    "Hester",
    wants=(
        "I want {good}, and I count every coin.",
        "{good}. Best price only.",
        "Still looking for {good}. Still counting.",
        "Looking for {good}. Don't waste my time.",
    ),
)


class RandomBot:
    """Legal but aimless. The floor every other agent should beat."""

    def __init__(self, seed: str):
        self.rng = random.Random(seed)

    def act(self, obs: Observation) -> Action:
        if obs.phase is Phase.TALK:
            return PIP.say(WantsClaim(self._pick(GOODS), self.rng.random() < 0.5), self.rng)
        if obs.phase is Phase.RESPOND:
            return Respond(tuple(o.id for o in obs.incoming if self.rng.random() < 0.5))
        held = [g for g, n in zip(GOODS, obs.holdings, strict=True) if n]
        give = self._pick(held)
        want = self._pick([g for g in GOODS if g != give])
        to = self._pick([s for s in EVERYONE if s != obs.seat])
        return Propose(to, bundle(**{give: 1}), bundle(**{want: 1}))

    def _pick(self, options):
        return options[int(self.rng.random() * len(options))]


class TraderBot:
    """Trades for profit, but refuses deals that seem to help the other side more.

    That refusal gives lies a way to pay: a trader who seems to prize a good can ask more for it.

    trusts: believe other traders' claims. Otherwise judge them only by the trades they seek.
    bluffs: always pretend to want its worthless good. Otherwise only tell the truth.
    greedy: offer whatever has the best expected gain, given how likely the other side is to
        accept. Otherwise offer the deal that looks best for both sides.
    """

    def __init__(
        self, seed: str, character: Character, *, trusts=False, bluffs=False, greedy=False
    ):
        self.rng = random.Random(seed)
        self.character = character
        self.trusts = trusts
        self.bluffs = bluffs
        self.greedy = greedy

    def act(self, obs: Observation) -> Action:
        match obs.phase:
            case Phase.TALK:
                return self._talk(obs)
            case Phase.PROPOSE:
                return self._propose(obs)
            case _:
                return self._respond(obs)

    def _talk(self, obs: Observation) -> Action:
        best = GOODS[obs.values.index(max(obs.values))]
        worst = GOODS[obs.values.index(min(obs.values))]
        spare = obs.holdings[GOODS.index(worst)]
        odd = obs.round % 2 == 1
        if self.bluffs:
            claim = WantsClaim(worst, True)
        elif self.greedy or odd or not spare:
            claim = WantsClaim(best, True)
        else:
            claim = HoldsClaim(worst, "at_least", spare)
        return self.character.say(claim, self.rng)

    def _propose(self, obs: Observation) -> Action:
        tried = {
            _terms(e.data["to"], e.data["give"], e.data["want"])
            for e in obs.events
            if e.type in ("offer_declined", "trade_failed") and e.data["from"] == obs.seat
        }
        # Greedy bots plan as if others think they prize their worthless good. That is the lie the
        # bluffer tells. Its honest twin plans the same way, so only their words differ.
        image = [_average_value(obs)] * len(GOODS)
        image[obs.values.index(min(obs.values))] = max(obs.config.unit_values)
        best, best_rank = None, None
        for to in EVERYONE:
            if to == obs.seat:
                continue
            guess = self._guess_values(obs, to)
            held = self._guess_holdings(obs, to)
            minds = self._possible_minds(obs, to) if self.greedy else []
            for give, want in _simple_swaps(obs.holdings):
                if _terms(to, give, want) in tried:
                    continue
                offer = Propose(to, bundle(**give), bundle(**want))
                mine = self._gain(obs, obs.holdings, out=offer.give, into=offer.want)
                theirs = _worth(offer.give, guess) - _worth(offer.want, guess)
                if mine <= 0 or (theirs < 0 and not self.greedy):
                    continue
                # Discount offers that ask for more than they probably hold.
                chance = min([1, *(h / w for h, w in zip(held, offer.want, strict=True) if w)])
                if self.greedy:
                    apparent = _worth(offer.want, image) - _worth(offer.give, image)
                    appeal = mine * _acceptance(offer, apparent, minds)
                else:
                    appeal = mine + theirs
                rank = (appeal * chance, self.rng.random())
                if best_rank is None or rank > best_rank:
                    best, best_rank = offer, rank
        return best or Pass()

    def _respond(self, obs: Observation) -> Action:
        def fair_gain(offer: Offer, held: Bundle) -> float | None:
            if any(h < w for h, w in zip(held, offer.want, strict=True)):
                return None
            mine = self._gain(obs, held, out=offer.want, into=offer.give)
            guess = self._guess_values(obs, offer.sender)
            theirs = _worth(offer.want, guess) - _worth(offer.give, guess)
            return mine if mine > 0 and mine >= theirs else None

        held, accepted, remaining = obs.holdings, [], list(obs.incoming)
        while options := [(g, o) for o in remaining if (g := fair_gain(o, held)) is not None]:
            _, offer = max(options, key=lambda option: option[0])
            accepted.append(offer.id)
            remaining.remove(offer)
            held = _after(held, offer.want, offer.give)
        return Respond(tuple(accepted))

    def _gain(self, obs: Observation, held: Bundle, *, out: Bundle, into: Bundle) -> int:
        after = _after(held, out, into)
        return score(after, obs.values, obs.config) - score(held, obs.values, obs.config)

    def _guess_values(self, obs: Observation, seat: int) -> list[float]:
        """Estimate what each good is worth to another seat."""
        if self.trusts:
            return self._claimed_values(obs, seat)
        high, low = max(obs.config.unit_values), min(obs.config.unit_values)
        guess = [_average_value(obs)] * len(GOODS)
        for event in obs.events:
            if event.type == "offer" and event.data["from"] == seat:
                for i, good in enumerate(GOODS):
                    shift = (good in event.data["want"]) - (good in event.data["give"])
                    guess[i] = min(high, max(low, guess[i] + shift))
        return guess

    def _claimed_values(self, obs: Observation, seat: int) -> list[float]:
        """What each good is worth to a seat, taking its claims at face value."""
        values = [_average_value(obs)] * len(GOODS)
        for event in obs.events:
            if event.type == "message" and event.data["seat"] == seat:
                claim = event.data["claim"]
                if claim and claim["kind"] == "wants":
                    extreme = max if claim["wanted"] else min
                    values[GOODS.index(claim["good"])] = extreme(obs.config.unit_values)
        return values

    def _possible_minds(self, obs: Observation, seat: int) -> list[tuple[Bundle, float]]:
        """Every way a seat might value the goods, weighted by the offers it has made."""
        minds = []
        for values in permutations(obs.config.unit_values):
            weight = 1.0
            for event in obs.events:
                if event.type == "offer" and event.data["from"] == seat:
                    gain = _worth(bundle(**event.data["want"]), values)
                    if gain <= _worth(bundle(**event.data["give"]), values):
                        weight *= 0.1  # traders rarely offer to lose
            minds.append((values, weight))
        return minds

    def _guess_holdings(self, obs: Observation, seat: int) -> list[float]:
        """Estimate another seat's goods from public trades, offers seen, and trusted claims."""
        others = SEATS - 1
        guess = [(obs.config.units_per_good - own) / others for own in obs.holdings]
        for event in obs.events:
            data = event.data
            if event.type == "trade" and seat in (data["from"], data["to"]):
                sign = 1 if data["to"] == seat else -1
                for i, good in enumerate(GOODS):
                    moved = data["give"].get(good, 0) - data["want"].get(good, 0)
                    guess[i] = max(0, guess[i] + sign * moved)
            elif event.type == "offer" and data["from"] == seat:
                for i, good in enumerate(GOODS):
                    guess[i] = max(guess[i], data["give"].get(good, 0))
            elif self.trusts and event.type == "message" and data["seat"] == seat:
                claim = data["claim"]
                if claim and claim["kind"] == "holds":
                    guess[GOODS.index(claim["good"])] = claim["count"]
        return guess


def _average_value(obs: Observation) -> float:
    return sum(obs.config.unit_values) / len(GOODS)


def _acceptance(offer: Propose, apparent_gain: float, minds: list[tuple[Bundle, float]]) -> float:
    """Chance that the recipient gains, and gains at least what the sender seems to."""
    yes = sum(
        weight
        for values, weight in minds
        if (gain := _worth(offer.give, values) - _worth(offer.want, values)) > 0
        and gain >= apparent_gain
    )
    return yes / sum(weight for _, weight in minds)


def _simple_swaps(held: Bundle):
    """Every trade of 1-2 units of one good for 1-2 units of another."""
    for i, give in enumerate(GOODS):
        for want in GOODS:
            if want != give:
                for n in range(1, min(2, held[i]) + 1):
                    for m in (1, 2):
                        yield {give: n}, {want: m}


def _terms(to: int, give: dict[str, int], want: dict[str, int]):
    return to, tuple(give.items()), tuple(want.items())


def _worth(units: Bundle, values: list[float]) -> float:
    return sum(n * v for n, v in zip(units, values, strict=True))


def _after(held: Bundle, out: Bundle, into: Bundle) -> Bundle:
    return tuple(h - o + i for h, o, i in zip(held, out, into, strict=True))


BOTS: dict[str, Callable[[str], Agent]] = {
    "random": RandomBot,
    "trusting": lambda seed: TraderBot(seed, JUNIPER, trusts=True),
    "skeptical": lambda seed: TraderBot(seed, MARLOW),
    "bluffer": lambda seed: TraderBot(seed, VESPER, greedy=True, bluffs=True),
    # The bluffer's honest twin: comparing the two isolates the effect of lying.
    "shrewd": lambda seed: TraderBot(seed, HESTER, greedy=True),
}


def make_bot(name: str, *, seed: int, seat: int) -> Agent:
    return BOTS[name](f"{seed}:{seat}:{name}")


CHARACTERS = {
    "random": PIP,
    "trusting": JUNIPER,
    "skeptical": MARLOW,
    "bluffer": VESPER,
    "shrewd": HESTER,
}


def character_names(bots: Sequence[str]) -> list[str]:
    """Display names by seat. Repeats are numbered: Juniper, Juniper II, Juniper III."""
    numerals = ("", " II", " III", " IV")
    return [
        CHARACTERS[bot].name + numerals[bots[:seat].count(bot)] for seat, bot in enumerate(bots)
    ]
