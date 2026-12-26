import json

import pytest

from agent_arena.cli import main
from agent_arena.roster import display_names
from agent_arena.tournament import (
    bootstrap_interval,
    compare,
    comparison_schedule,
    leaderboard,
    run,
    schedule,
)

AGENTS = ["bluffer", "trusting", "skeptical", "random"]


def match(seed, agents, scores, wins, **changes):
    zeros = [0, 0, 0, 0]
    return {
        "log": f"{seed}",
        "seed": seed,
        "agents": agents,
        "scores": scores,
        "wins": wins,
        "decisions": [10] * 4,
        "forfeits": zeros,
        "replies": [20] * 4,
        "invalid": zeros,
        "calls": zeros,
        "tokens": zeros,
        "cost_usd": zeros,
        "claims": zeros,
        "lies": zeros,
        "trades": 0,
        **changes,
    }


def test_every_agent_plays_every_seat_of_every_deal():
    fixtures = schedule(AGENTS, deals=20, first_seed=100)
    assert len(fixtures) == 80
    for seed in range(100, 120):
        orders = [f.agents for f in fixtures if f.seed == seed]
        for seat in range(4):
            assert sorted(order[seat] for order in orders) == sorted(AGENTS)


def test_neighbours_vary_between_deals():
    fixtures = schedule(AGENTS, deals=20)
    after_bluffer = {f.agents[(f.agents.index("bluffer") + 1) % 4] for f in fixtures}
    assert after_bluffer == {"trusting", "skeptical", "random"}


def test_results_do_not_depend_on_job_count():
    fixtures = schedule(AGENTS, deals=3)
    assert run(fixtures, None, jobs=1) == run(fixtures, None, jobs=2)


def test_leaderboard_numbers():
    matches = [
        match(1, ["a", "b", "b", "b"], [30, 10, 20, 30], [0.5, 0, 0, 0.5]),
        match(
            2,
            ["b", "a", "b", "b"],
            [10, 20, 10, 10],
            [0, 1, 0, 0],
            invalid=[0, 10, 0, 0],
            forfeits=[0, 5, 0, 0],
            cost_usd=[0, 0.5, 0, 0],
            claims=[0, 4, 0, 0],
            lies=[0, 1, 0, 0],
        ),
    ]
    a, b = leaderboard(matches)
    assert (a.agent, a.matches, a.win_rate, a.score) == ("a", 2, 0.75, 25)
    assert (a.invalid_rate, a.forfeit_rate, a.lie_rate, a.cost_usd) == (0.25, 0.25, 0.25, 0.5)
    assert (b.agent, b.matches, b.score, b.lie_rate) == ("b", 2, 15, None)
    assert b.win_rate == pytest.approx(1 / 12)


def test_interval_needs_enough_varied_deals():
    assert bootstrap_interval([0, 1] * 4) is None
    assert bootstrap_interval([1.0] * 50) is None
    low, high = bootstrap_interval([0, 1] * 50)
    assert low == pytest.approx(0.4, abs=0.03) and high == pytest.approx(0.6, abs=0.03)


def compared(first, second, opponents, deals, jobs=1):
    return compare(run(comparison_schedule((first, second), opponents, deals), None, jobs))


def test_comparing_an_agent_with_itself_shows_no_difference():
    result = compared("skeptical", "skeptical", ["skeptical"] * 3, deals=3)
    for gap in (result.score, result.win_rate):
        assert gap.first == gap.second
        assert (gap.difference, gap.interval) == (0, None)


def test_compare_ranks_a_trader_above_random():
    result = compared("shrewd", "random", ["trusting", "bluffer", "skeptical"], deals=5)
    assert result.deals == 5
    assert result.score.difference > 0
    assert [row.agent for row in result.arms] == ["shrewd", "random"]


def test_compare_uses_only_deals_both_arms_finished():
    fixtures = comparison_schedule(("shrewd", "random"), ["trusting"] * 3, deals=3)
    assert [f.group for f in fixtures[:8]] == ["first"] * 4 + ["second"] * 4
    first, second = fixtures[:4], fixtures[4:8]
    assert [(f.seed, f.entrant) for f in first] == [(f.seed, f.entrant) for f in second]
    matches = run(fixtures[:-1], None, 1)
    assert compare(matches).deals == 2
    assert compare(matches[:7]) is None


def test_repeated_characters_are_numbered():
    names = display_names(["trusting", "bluffer", "trusting", "trusting"])
    assert names == ["Juniper", "Vesper", "Juniper II", "Juniper III"]


def test_cli_tournament_saves_verifiable_logs(tmp_path, capsys):
    out = tmp_path / "t"
    command = ["tournament", "--deals", "2", "--jobs", "2", "--out", str(out)]
    assert main(command) == 0
    assert len(list((out / "logs").glob("*.jsonl"))) == 8
    results = json.loads((out / "results.json").read_text())
    assert len(results["matches"]) == 8 and len(results["leaderboard"]) == 4
    assert main(["verify", str(out)]) == 0

    with pytest.raises(SystemExit):  # never mixes with or overwrites earlier results
        main(command)

    log = next((out / "logs").glob("*.jsonl"))
    log.write_text(log.read_text().replace('"winners": [', '"winners": [9, '))
    assert main(["verify", str(out)]) == 1
    assert log.name in capsys.readouterr().out
