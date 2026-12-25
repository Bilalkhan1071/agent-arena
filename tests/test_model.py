import pytest

from agent_arena.model import (
    HoldsClaim,
    IllegalAction,
    Pass,
    Propose,
    Respond,
    Talk,
    WantsClaim,
    action_from_json,
    action_to_json,
    bundle,
)


@pytest.mark.parametrize(
    "action",
    [
        Pass(),
        Talk("hi"),
        Talk("", HoldsClaim("ore", "at_most", 2)),
        Talk("", WantsClaim("salt", False)),
        Propose(2, bundle(ore=1), bundle(silk=2, salt=1)),
        Respond(("r1s0", "r1s2")),
    ],
)
def test_actions_round_trip(action):
    assert action_from_json(action_to_json(action)) == action


@pytest.mark.parametrize(
    "data",
    [
        None,
        [],
        "pass",
        {},
        {"type": "steal"},
        {"type": ["pass"]},
        {"type": "pass", "extra": 1},
        {"type": "talk", "text": 5},
        {"type": "talk", "claim": {"kind": "holds", "good": "gold"}},
        {"type": "talk", "claim": {"kind": "holds", "good": ["ore"]}},
        {"type": "talk", "claim": {"kind": "holds", "good": "ore", "comparison": "about"}},
        {"type": "talk", "claim": {"kind": "wants", "good": "ore", "wanted": "yes"}},
        {"type": "propose", "to": 1, "give": {"ore": 1}},
        {"type": "propose", "to": True, "give": {"ore": 1}, "want": {"silk": 1}},
        {"type": "propose", "to": 1, "give": {"gold": 1}, "want": {"silk": 1}},
        {"type": "propose", "to": 1, "give": {"ore": 1.5}, "want": {"silk": 1}},
        {"type": "respond", "accept": "r1s0"},
        {"type": "respond", "accept": [1]},
    ],
)
def test_malformed_actions_are_rejected(data):
    with pytest.raises(IllegalAction):
        action_from_json(data)
