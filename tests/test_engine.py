import pytest

from agent_arena.engine import (
    Deal,
    claim_is_true,
    deal,
    new_game,
    observe,
    pending_seats,
    score,
    scores,
    step,
    validate,
)
from agent_arena.model import (
    GameConfig,
    HoldsClaim,
    IllegalAction,
    Pass,
    Phase,
    Propose,
    Respond,
    Talk,
    WantsClaim,
    bundle,
)

CONFIG = GameConfig()
# Seat N holds only good N and most values good N+1.
START = Deal(
    holdings=((8, 0, 0, 0), (0, 8, 0, 0), (0, 0, 8, 0), (0, 0, 0, 8)),
    values=((0, 4, 3, 1), (1, 0, 4, 3), (3, 1, 0, 4), (4, 3, 1, 0)),
)


def advance(state, **by_seat):
    """Step with the given actions (s0=..., s1=...) and Pass for every other pending seat."""
    actions = {seat: by_seat.get(f"s{seat}", Pass()) for seat in pending_seats(state)}
    return step(state, actions)[0]


def at_propose():
    return advance(new_game(START))


def types(state):
    return [event.type for event in state.history]


def test_deal_is_seeded_and_conserves_goods():
    assert deal(7) == deal(7)
    assert deal(7) != deal(8)
    for seed in range(50):
        start = deal(seed)
        assert [sum(column) for column in zip(*start.holdings, strict=True)] == [8] * 4
        assert [sum(hand) for hand in start.holdings] == [8] * 4
        assert all(sorted(values) == [0, 1, 3, 4] for values in start.values)


def test_deal_is_pinned():
    # A change here means old seeds and logs no longer reproduce.
    assert deal(1) == Deal(
        holdings=((2, 1, 2, 3), (0, 3, 4, 1), (2, 2, 2, 2), (4, 2, 0, 2)),
        values=((3, 1, 0, 4), (1, 0, 4, 3), (0, 4, 3, 1), (3, 4, 1, 0)),
    )


def test_score_counts_units_and_contract():
    values = (4, 3, 1, 0)
    assert score((4, 2, 1, 1), values, CONFIG) == 23
    assert score((5, 1, 1, 1), values, CONFIG) == 24 + CONFIG.contract_bonus


@pytest.mark.parametrize(
    ("claim", "expected"),
    [
        (HoldsClaim("ore", "at_least", 8), True),
        (HoldsClaim("ore", "at_least", 9), False),
        (HoldsClaim("silk", "at_most", 0), True),
        (HoldsClaim("ore", "at_most", 7), False),
        (WantsClaim("silk", True), True),
        (WantsClaim("silk", False), False),
        (WantsClaim("salt", True), False),
        (WantsClaim("salt", False), True),
    ],
)
def test_claims_are_checked(claim, expected):
    assert claim_is_true(claim, START.holdings[0], START.values[0], CONFIG) is expected


def test_accepted_trade_moves_goods():
    state = advance(at_propose(), s0=Propose(1, bundle(ore=2), bundle(silk=3)))
    assert pending_seats(state) == (1,)
    state = advance(state, s1=Respond(("r1s0",)))
    assert state.holdings[0] == (6, 3, 0, 0)
    assert state.holdings[1] == (2, 5, 0, 0)
    assert (state.round, state.phase) == (2, Phase.TALK)
    assert scores(state)[0] == 12


def test_unanswered_offer_is_declined():
    state = advance(at_propose(), s0=Propose(1, bundle(ore=2), bundle(silk=3)))
    state = advance(state)
    assert state.holdings == START.holdings
    assert types(state)[-1] == "offer_declined"


def test_respond_phase_is_skipped_without_offers():
    state = advance(at_propose())
    assert (state.round, state.phase) == (2, Phase.TALK)


def rival_offers(state):
    """Seats 0 and 1 each ask seat 3 for all of its salt."""
    return advance(
        state,
        s0=Propose(3, bundle(ore=1), bundle(salt=8)),
        s1=Propose(3, bundle(silk=1), bundle(salt=8)),
    )


def test_acceptances_settle_in_listed_order_and_later_ones_can_fail():
    state = advance(rival_offers(at_propose()), s3=Respond(("r1s1", "r1s0")))
    assert state.holdings[1] == (0, 7, 0, 8)
    assert state.holdings[0] == START.holdings[0]
    assert types(state)[-2:] == ["trade", "trade_failed"]


@pytest.mark.parametrize(("round_number", "winner"), [(1, 0), (2, 1)])
def test_settlement_priority_rotates_each_round(round_number, winner):
    state = at_propose()
    while state.round < round_number or state.phase is not Phase.PROPOSE:
        state = advance(state)
    # Seat 0 spends all its ore in either trade, so only the first to settle succeeds.
    state = advance(
        state,
        s0=Propose(1, bundle(ore=8), bundle(silk=1)),
        s2=Propose(0, bundle(spice=1), bundle(ore=8)),
    )
    offer = f"r{round_number}s"
    state = advance(state, s0=Respond((offer + "2",)), s1=Respond((offer + "0",)))
    assert state.holdings[2 if winner == 0 else 1][0] == 8


@pytest.mark.parametrize(
    "action",
    [
        Propose(0, bundle(ore=1), bundle(silk=1)),
        Propose(4, bundle(ore=1), bundle(silk=1)),
        Propose(-1, bundle(ore=1), bundle(silk=1)),
        Propose(1, bundle(ore=9), bundle(silk=1)),
        Propose(1, bundle(silk=1), bundle(ore=1)),
        Propose(1, bundle(), bundle(silk=1)),
        Propose(1, bundle(ore=1), bundle()),
        Propose(1, bundle(ore=-1), bundle(silk=1)),
        Propose(1, bundle(ore=2), bundle(ore=1)),
        Talk("wrong phase"),
        Respond(()),
    ],
)
def test_illegal_proposals_are_rejected(action):
    with pytest.raises(IllegalAction):
        validate(at_propose(), 0, action)


def test_only_the_recipient_can_accept_and_only_once():
    state = advance(
        at_propose(),
        s0=Propose(1, bundle(ore=1), bundle(silk=1)),
        s1=Propose(2, bundle(silk=1), bundle(spice=1)),
    )
    for seat, accept in [(2, ("r1s0",)), (1, ("r1s0", "r1s0")), (0, ())]:
        with pytest.raises(IllegalAction):
            validate(state, seat, Respond(accept))


def test_long_message_is_rejected():
    with pytest.raises(IllegalAction):
        validate(new_game(START), 0, Talk("x" * 241))


def test_step_needs_every_pending_seat():
    with pytest.raises(ValueError):
        step(new_game(START), {0: Pass()})


def test_game_ends_after_last_round_and_ties_share_the_win():
    state = new_game(START)
    while state.phase is not Phase.DONE:
        state = advance(state)
    assert state.round == CONFIG.rounds
    assert pending_seats(state) == ()
    assert state.history[-1].data["winners"] == [0, 1, 2, 3]


# Hidden information


def test_observation_does_not_depend_on_other_seats_secrets():
    changed = Deal(
        holdings=(START.holdings[0], (0, 0, 8, 0), (0, 8, 0, 0), START.holdings[3]),
        values=(START.values[0], (4, 3, 1, 0), (0, 1, 3, 4), (1, 0, 4, 3)),
    )
    claim = Talk("hello", WantsClaim("ore", True))  # true in one deal, false in the other
    one = advance(new_game(START), s2=claim)
    two = advance(new_game(changed), s2=claim)
    assert one.history != two.history
    assert observe(one, 0) == observe(two, 0)


def test_claim_truth_is_never_observed():
    state = advance(new_game(START), s0=Talk("trust me", WantsClaim("ore", True)))
    assert "claim_checked" in types(state)
    for seat in range(4):
        assert [e.type for e in observe(state, seat).events] == ["message"]


def test_offers_are_private_until_they_trade():
    state = advance(at_propose(), s0=Propose(1, bundle(ore=1), bundle(silk=1)))
    assert observe(state, 1).incoming and not observe(state, 0).incoming
    declined = advance(state)
    traded = advance(state, s1=Respond(("r1s0",)))
    for outsider in (2, 3):
        assert not observe(state, outsider).incoming
        assert not observe(declined, outsider).events
        assert [e.type for e in observe(traded, outsider).events] == ["trade"]


def test_agent_cannot_change_the_game_through_its_observation():
    state = advance(new_game(START), s0=Talk("original"))
    observe(state, 1).events[0].data["text"] = "tampered"
    assert state.history[0].data["text"] == "original"
