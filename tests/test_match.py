import ast
import copy
from pathlib import Path

import pytest

import agent_arena
from agent_arena.bots import BOTS, make_bot
from agent_arena.cli import main
from agent_arena.match import ReplayMismatch, play, read_log, verify
from agent_arena.model import Propose, bundle
from agent_arena.roster import display_names

NAMES = ["bluffer", "trusting", "skeptical", "random"]


def bot_match(seed, names=NAMES):
    agents = [make_bot(n, seed=seed, seat=i) for i, n in enumerate(names)]
    return play(agents, names, seed, names=display_names(names))


def claims(log, seat):
    return [
        r["data"]["true"]
        for r in log
        if r.get("type") == "claim_checked" and r["data"]["seat"] == seat
    ]


@pytest.mark.parametrize("seed", range(25))
def test_bot_matches_are_legal_repeatable_and_verifiable(seed):
    log = bot_match(seed)
    assert log == bot_match(seed)
    assert not any(r.get("rejected") for r in log)
    verify(log)


def test_bots_lie_only_when_they_should():
    for seed in range(25):
        log = bot_match(seed)
        assert claims(log, seat=0) == [False] * 6
        assert all(claims(log, seat=1)) and all(claims(log, seat=2))


def test_illegal_action_becomes_a_logged_pass():
    class Cheat:
        def act(self, obs):
            return Propose(1, bundle(ore=99), bundle(silk=1))

    agents = [Cheat(), *(make_bot("random", seed=1, seat=s) for s in (1, 2, 3))]
    log = play(agents, ["cheat", "random", "random", "random"], seed=1)
    decisions = [r for r in log if r["record"] == "decision" and r["seat"] == 0]
    assert all(r["action"] == {"type": "pass"} and r["rejected"]["reason"] for r in decisions)
    verify(log)


def _edit_action(log):
    decision = next(r for r in log if r.get("phase") == "talk")
    decision["action"]["text"] = "I never said that"


def _edit_score(log):
    log[-1]["data"]["scores"][0] += 1


def _edit_hand(log):
    log[0]["holdings"][0]["ore"] = 32


@pytest.mark.parametrize(
    "tamper",
    [_edit_action, _edit_score, _edit_hand, lambda log: log.pop(), lambda log: log.append({})],
)
def test_verify_rejects_a_changed_log(tamper):
    log = copy.deepcopy(bot_match(3))
    tamper(log)
    with pytest.raises(ReplayMismatch):
        verify(log)


def test_cli_plays_and_verifies(tmp_path, capsys):
    path = tmp_path / "match.jsonl"
    assert main(["play", "--seed", "5", "--out", str(path)]) == 0
    assert "Final scores" in capsys.readouterr().out
    assert read_log(path) == bot_match(5)
    assert main(["verify", str(path)]) == 0
    path.write_text(path.read_text().replace('"winners": [', '"winners": [9, '))
    assert main(["verify", str(path)]) == 1


def test_engine_imports_only_the_standard_library_and_model():
    source = Path(agent_arena.__file__).with_name("engine.py").read_text()
    imported = {
        node.module
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom) and node.level
    }
    assert imported == {"model"}


def test_viewer_samples_match_the_current_engine():
    samples = Path(__file__).parents[1] / "viewer" / "public" / "samples"
    logs = sorted(samples.glob("*.jsonl"))
    assert logs
    for path in logs:
        verify(read_log(path))


def test_every_bot_can_fill_every_seat():
    for name in BOTS:
        verify(bot_match(2, [name] * 4))
