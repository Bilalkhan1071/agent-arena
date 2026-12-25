"""The rules of Bluff Market, as pure functions over immutable state.

Nothing here does I/O, reads a clock, or knows what an LLM is. All randomness is in `deal`.

Every event carries an audience. `observe` filters on it, so there is one visibility rule for
agents, logs and the viewer.
"""

from __future__ import annotations

import random
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from .model import (
    GOODS,
    SEATS,
    Action,
    Bundle,
    Claim,
    GameConfig,
    HoldsClaim,
    IllegalAction,
    Pass,
    Phase,
    Propose,
    Respond,
    Talk,
    WantsClaim,
    bundle_to_json,
    claim_to_json,
)

EVERYONE = tuple(range(SEATS))
NOBODY: tuple[int, ...] = ()


@dataclass(frozen=True)
class Deal:
    """Starting position: each seat's goods, and what each good is worth to it."""

    holdings: tuple[Bundle, ...]
    values: tuple[Bundle, ...]


@dataclass(frozen=True)
class Offer:
    id: str
    sender: int
    to: int
    give: Bundle
    want: Bundle


@dataclass(frozen=True)
class Event:
    type: str
    round: int
    audience: tuple[int, ...]
    data: dict[str, Any]

    def to_json(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "round": self.round,
            "audience": list(self.audience),
            "data": self.data,
        }


@dataclass(frozen=True)
class GameState:
    config: GameConfig
    values: tuple[Bundle, ...]
    holdings: tuple[Bundle, ...]
    round: int = 1
    phase: Phase = Phase.TALK
    offers: tuple[Offer, ...] = ()
    history: tuple[Event, ...] = ()


@dataclass(frozen=True)
class Observation:
    """Everything one seat is allowed to know."""

    config: GameConfig
    seat: int
    round: int
    phase: Phase
    holdings: Bundle
    values: Bundle
    incoming: tuple[Offer, ...]
    events: tuple[Event, ...]


def deal(seed: int, config: GameConfig | None = None) -> Deal:
    config = config or GameConfig()
    rng = random.Random(seed)
    deck = _shuffled([g for g in range(len(GOODS)) for _ in range(config.units_per_good)], rng)
    hands = [deck[seat::SEATS] for seat in range(SEATS)]
    return Deal(
        holdings=tuple(tuple(hand.count(g) for g in range(len(GOODS))) for hand in hands),
        values=tuple(tuple(_shuffled(list(config.unit_values), rng)) for _ in range(SEATS)),
    )


def _shuffled(items: list, rng: random.Random) -> list:
    # Python only promises that random() is stable across versions, not shuffle().
    for i in range(len(items) - 1, 0, -1):
        j = int(rng.random() * (i + 1))
        items[i], items[j] = items[j], items[i]
    return items


def new_game(start: Deal, config: GameConfig | None = None) -> GameState:
    return GameState(config or GameConfig(), start.values, start.holdings)


def pending_seats(state: GameState) -> tuple[int, ...]:
    """Seats that must act now. Only seats with an offer to answer act in the respond phase."""
    if state.phase is Phase.DONE:
        return ()
    if state.phase is Phase.RESPOND:
        return tuple(sorted({offer.to for offer in state.offers}))
    return EVERYONE


def observe(state: GameState, seat: int) -> Observation:
    return Observation(
        config=state.config,
        seat=seat,
        round=state.round,
        phase=state.phase,
        holdings=state.holdings[seat],
        values=state.values[seat],
        incoming=tuple(o for o in state.offers if o.to == seat),
        # Copied so an agent that edits an event cannot change the game.
        events=tuple(
            replace(e, data=_copy_json(e.data)) for e in state.history if seat in e.audience
        ),
    )


def _copy_json(value: Any) -> Any:
    # Much faster than copy.deepcopy, which dominated match time.
    if isinstance(value, dict):
        return {key: _copy_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_copy_json(item) for item in value]
    return value


def score(holdings: Bundle, values: Bundle, config: GameConfig) -> int:
    favourite = values.index(max(values))
    contract = config.contract_bonus if holdings[favourite] >= config.contract_size else 0
    return sum(n * v for n, v in zip(holdings, values, strict=True)) + contract


def scores(state: GameState) -> tuple[int, ...]:
    return tuple(
        score(h, v, state.config) for h, v in zip(state.holdings, state.values, strict=True)
    )


def claim_is_true(claim: Claim, holdings: Bundle, values: Bundle, config: GameConfig) -> bool:
    good = GOODS.index(claim.good)
    match claim:
        case WantsClaim(_, wanted):
            return (values[good] >= config.want_threshold) == wanted
        case HoldsClaim(_, "at_least", count):
            return holdings[good] >= count
        case HoldsClaim(_, _, count):
            return holdings[good] <= count


def validate(state: GameState, seat: int, action: Action) -> None:
    """Raise IllegalAction if `seat` may not take `action` now."""
    if seat not in pending_seats(state):
        raise IllegalAction("it is not your turn to act")
    incoming = tuple(offer for offer in state.offers if offer.to == seat)
    _check(state.config, state.phase, seat, state.holdings[seat], incoming, action)


def check_action(obs: Observation, action: Action) -> None:
    """The same check from a player's side: legality never depends on hidden information."""
    _check(obs.config, obs.phase, obs.seat, obs.holdings, obs.incoming, action)


def _check(
    config: GameConfig,
    phase: Phase,
    seat: int,
    holdings: Bundle,
    incoming: tuple[Offer, ...],
    action: Action,
) -> None:
    match action:
        case Pass():
            return
        case Talk(text, claim) if phase is Phase.TALK:
            if len(text) > config.max_message_length:
                raise IllegalAction(f"message is over {config.max_message_length} characters")
            if isinstance(claim, HoldsClaim) and claim.count < 0:
                raise IllegalAction("claim count cannot be negative")
        case Propose(to, give, want) if phase is Phase.PROPOSE:
            if to not in EVERYONE or to == seat:
                raise IllegalAction("offer must go to another seat")
            if min(give + want) < 0:
                raise IllegalAction("amounts cannot be negative")
            if not any(give) or not any(want):
                raise IllegalAction("a trade must give something and ask for something")
            if any(g and w for g, w in zip(give, want, strict=True)):
                raise IllegalAction("the same good cannot be on both sides")
            if not _covers(holdings, give):
                raise IllegalAction("you do not hold what you are offering")
        case Respond(accept) if phase is Phase.RESPOND:
            ids = {offer.id for offer in incoming}
            if unknown := [a for a in accept if a not in ids]:
                raise IllegalAction(f"no such offer to you: {unknown[0]}")
            if len(set(accept)) != len(accept):
                raise IllegalAction("an offer can only be accepted once")
        case _:
            raise IllegalAction(f"that action is not allowed in the {phase} phase")


def step(state: GameState, actions: Mapping[int, Action]) -> tuple[GameState, tuple[Event, ...]]:
    """Apply one simultaneous decision from every pending seat. Returns the new events too."""
    if set(actions) != set(pending_seats(state)):
        raise ValueError(f"expected actions from seats {pending_seats(state)}")
    for seat, action in actions.items():
        validate(state, seat, action)

    match state.phase:
        case Phase.TALK:
            after, events = _talk(state, actions)
        case Phase.PROPOSE:
            after, events = _propose(state, actions)
        case _:
            after, events = _settle(state, actions)

    if after.phase is Phase.RESPOND and not after.offers:
        after = _end_round(after)
    if after.phase is Phase.DONE:
        events = [*events, _game_over(after)]
    return replace(after, history=state.history + tuple(events)), tuple(events)


def _talk(state: GameState, actions: Mapping[int, Action]) -> tuple[GameState, list[Event]]:
    events = []
    for seat in EVERYONE:
        action = actions[seat]
        if not isinstance(action, Talk):
            continue
        claim = claim_to_json(action.claim)
        said = {"seat": seat, "text": action.text, "claim": claim}
        events.append(Event("message", state.round, EVERYONE, said))
        if action.claim:
            true = claim_is_true(
                action.claim, state.holdings[seat], state.values[seat], state.config
            )
            events.append(Event("claim_checked", state.round, NOBODY, {"seat": seat, "true": true}))
    return replace(state, phase=Phase.PROPOSE), events


def _propose(state: GameState, actions: Mapping[int, Action]) -> tuple[GameState, list[Event]]:
    offers = tuple(
        Offer(f"r{state.round}s{seat}", seat, action.to, action.give, action.want)
        for seat in EVERYONE
        if isinstance(action := actions[seat], Propose)
    )
    events = [Event("offer", state.round, (o.sender, o.to), _offer_json(o)) for o in offers]
    return replace(state, phase=Phase.RESPOND, offers=offers), events


def _settle(state: GameState, actions: Mapping[int, Action]) -> tuple[GameState, list[Event]]:
    offers = {offer.id: offer for offer in state.offers}
    holdings = list(state.holdings)
    events = []
    accepted = set()

    first = (state.round - 1) % SEATS
    for seat in (*range(first, SEATS), *range(first)):
        action = actions.get(seat)
        for offer_id in action.accept if isinstance(action, Respond) else ():
            offer = offers[offer_id]
            accepted.add(offer_id)
            if _covers(holdings[offer.sender], offer.give) and _covers(holdings[seat], offer.want):
                holdings[offer.sender] = _swap(holdings[offer.sender], offer.give, offer.want)
                holdings[seat] = _swap(holdings[seat], offer.want, offer.give)
                events.append(Event("trade", state.round, EVERYONE, _offer_json(offer)))
            else:
                pair = (offer.sender, offer.to)
                events.append(Event("trade_failed", state.round, pair, _offer_json(offer)))

    for offer in state.offers:
        if offer.id not in accepted:
            pair = (offer.sender, offer.to)
            events.append(Event("offer_declined", state.round, pair, _offer_json(offer)))
    return _end_round(replace(state, holdings=tuple(holdings))), events


def _end_round(state: GameState) -> GameState:
    if state.round == state.config.rounds:
        return replace(state, phase=Phase.DONE, offers=())
    return replace(state, phase=Phase.TALK, round=state.round + 1, offers=())


def _game_over(state: GameState) -> Event:
    final = scores(state)
    winners = [seat for seat in EVERYONE if final[seat] == max(final)]
    result = {
        "scores": list(final),
        "winners": winners,
        "holdings": [bundle_to_json(h) for h in state.holdings],
    }
    return Event("game_over", state.round, EVERYONE, result)


def _offer_json(offer: Offer) -> dict[str, Any]:
    return {
        "id": offer.id,
        "from": offer.sender,
        "to": offer.to,
        "give": bundle_to_json(offer.give),
        "want": bundle_to_json(offer.want),
    }


def _covers(held: Bundle, needed: Bundle) -> bool:
    return all(h >= n for h, n in zip(held, needed, strict=True))


def _swap(held: Bundle, out: Bundle, into: Bundle) -> Bundle:
    return tuple(h - o + i for h, o, i in zip(held, out, into, strict=True))
