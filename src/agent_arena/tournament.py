"""Run many matches and rank the agents.

Each deal is played four times, with the agents rotated so that each plays every hand once. Those
four matches share their luck, so uncertainty is calculated over deals, not matches.
"""

from __future__ import annotations

import json
import os
import random
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from statistics import mean
from typing import Any

from .bots import character_names, make_bot
from .engine import SEATS
from .match import Record, play, read_log, verify, write_log

MIN_DEALS_FOR_INTERVAL = 10
RESAMPLES = 2000

Interval = tuple[float, float]


@dataclass(frozen=True)
class Fixture:
    seed: int
    rotation: int
    agents: tuple[str, ...]  # by seat

    @property
    def filename(self) -> str:
        return f"deal-{self.seed:05d}-{self.rotation}.jsonl"


@dataclass(frozen=True)
class Row:
    """One agent's results. An agent entered more than once is averaged over its entries."""

    agent: str
    matches: int
    win_rate: float
    win_rate_interval: Interval | None
    score: float
    score_interval: Interval | None
    invalid_rate: float
    lie_rate: float | None


@dataclass(frozen=True)
class Comparison:
    win_rates: tuple[float, float]
    difference: float
    interval: Interval | None


def default_jobs() -> int:
    """Half the cores, so the computer stays usable."""
    return max(1, (os.cpu_count() or 1) // 2)


def schedule(agents: Sequence[str], deals: int, first_seed: int = 0) -> list[Fixture]:
    if len(agents) != SEATS:
        raise ValueError(f"a tournament needs exactly {SEATS} agents")
    fixtures = []
    for seed in range(first_seed, first_seed + deals):
        # Rotation alone never changes who sits next to whom, so vary the order between deals.
        rng = random.Random(f"order:{seed}")
        order = sorted(agents, key=lambda _: rng.random())
        for r in range(SEATS):
            fixtures.append(Fixture(seed, r, tuple(order[r:] + order[:r])))
    return fixtures


def run(fixtures: Sequence[Fixture], out: Path | None, jobs: int) -> list[Record]:
    """Play every fixture, saving logs to `out` if given. The result does not depend on `jobs`."""
    return _map(partial(_play_fixture, out=out), fixtures, jobs)


def verify_all(paths: Sequence[Path], jobs: int) -> None:
    _map(_verify_file, paths, jobs)


def _map(work, items: Sequence, jobs: int) -> list:
    if jobs == 1:
        return [work(item) for item in items]
    with ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(work, items, chunksize=max(1, len(items) // (jobs * 8))))


def _play_fixture(fixture: Fixture, out: Path | None) -> Record:
    ids = fixture.agents
    agents = [make_bot(name, seed=fixture.seed, seat=seat) for seat, name in enumerate(ids)]
    log = play(agents, ids, fixture.seed, names=character_names(ids))
    if out:
        write_log(log, out / fixture.filename)
    return {"log": fixture.filename, "seed": fixture.seed, **summarize(log)}


def _verify_file(path: Path) -> None:
    try:
        verify(read_log(path))
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error


def summarize(log: Sequence[Record]) -> Record:
    """The per-seat numbers the leaderboard needs from one match."""
    decisions, rejected, claims, lies = ([0] * SEATS for _ in range(4))
    trades = 0
    for record in log[1:]:
        if record["record"] == "decision":
            decisions[record["seat"]] += 1
            rejected[record["seat"]] += record["rejected"] is not None
        elif record["type"] == "claim_checked":
            claims[record["data"]["seat"]] += 1
            lies[record["data"]["seat"]] += not record["data"]["true"]
        elif record["type"] == "trade":
            trades += 1
    result = log[-1]["data"]
    winners = result["winners"]
    return {
        "agents": [agent["id"] for agent in log[0]["agents"]],
        "scores": result["scores"],
        "wins": [(seat in winners) / len(winners) for seat in range(SEATS)],
        "decisions": decisions,
        "rejected": rejected,
        "claims": claims,
        "lies": lies,
        "trades": trades,
    }


def leaderboard(matches: Sequence[Record]) -> list[Row]:
    rows = []
    for agent in sorted({name for match in matches for name in match["agents"]}):
        entries = [
            (match, seat)
            for match in matches
            for seat, name in enumerate(match["agents"])
            if name == agent
        ]

        def total(field: str, entries=entries) -> int:
            return sum(match[field][seat] for match, seat in entries)

        wins, scores = _by_deal(entries, "wins"), _by_deal(entries, "scores")
        rows.append(
            Row(
                agent=agent,
                matches=len({match["log"] for match, _ in entries}),
                win_rate=mean(wins),
                win_rate_interval=bootstrap_interval(wins),
                score=mean(scores),
                score_interval=bootstrap_interval(scores),
                invalid_rate=total("rejected") / total("decisions"),
                lie_rate=total("lies") / total("claims") if total("claims") else None,
            )
        )
    return sorted(rows, key=lambda row: (-row.win_rate, -row.score, row.agent))


def compare(
    first: str, second: str, opponent: str, *, deals: int, first_seed: int, jobs: int
) -> Comparison:
    """How much better `first` does than `second` in the same seats, hands and company.

    Each plays every deal against three copies of `opponent`. Pairing the deals removes most of
    the luck, so this detects smaller differences than two leaderboard rows can.
    """
    entrant = "?"  # keeps the entrant distinct from opponents of the same kind
    template = schedule([entrant, opponent, opponent, opponent], deals, first_seed)
    wins = []
    for agent in (first, second):
        fixtures = [
            Fixture(f.seed, f.rotation, tuple(agent if a == entrant else a for a in f.agents))
            for f in template
        ]
        matches = run(fixtures, None, jobs)
        seats = [f.agents.index(entrant) for f in template]
        wins.append(_by_deal(list(zip(matches, seats, strict=True)), "wins"))
    differences = [a - b for a, b in zip(*wins, strict=True)]
    return Comparison(
        win_rates=(mean(wins[0]), mean(wins[1])),
        difference=mean(differences),
        interval=bootstrap_interval(differences),
    )


def _by_deal(entries: Sequence[tuple[Record, int]], field: str) -> list[float]:
    deals: dict[int, list[float]] = {}
    for match, seat in entries:
        deals.setdefault(match["seed"], []).append(match[field][seat])
    return [mean(values) for values in deals.values()]


def bootstrap_interval(per_deal: Sequence[float]) -> Interval | None:
    """A 95% interval for the mean, from resampling deals.

    None if there are too few deals, or no variation to estimate from: resampling would then
    report false certainty.
    """
    if len(per_deal) < MIN_DEALS_FOR_INTERVAL or len(set(per_deal)) == 1:
        return None
    rng = random.Random(0)
    n = len(per_deal)
    means = sorted(sum(rng.choices(per_deal, k=n)) / n for _ in range(RESAMPLES))
    tail = round(RESAMPLES * 0.025)
    return means[tail], means[-tail - 1]


def save_results(path: Path, matches: Sequence[Record], rows: Sequence[Row]) -> None:
    results: dict[str, Any] = {"leaderboard": [asdict(row) for row in rows], "matches": matches}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")


def format_leaderboard(rows: Sequence[Row]) -> str:
    lines = [
        f"{'agent':<12}{'matches':>8}  {'win rate (95% interval)':<26}"
        f"{'avg score (95% interval)':<26}{'invalid':>8}{'lies':>7}"
    ]
    for row in rows:
        win = f"{row.win_rate:.1%}" + _interval(row.win_rate_interval, "{:.1%}")
        points = f"{row.score:.1f}" + _interval(row.score_interval, "{:.1f}")
        lies = "-" if row.lie_rate is None else f"{row.lie_rate:.0%}"
        lines.append(
            f"{row.agent:<12}{row.matches:>8}  {win:<26}{points:<26}"
            f"{row.invalid_rate:>8.1%}{lies:>7}"
        )
    return "\n".join(lines)


def _interval(interval: Interval | None, style: str) -> str:
    if interval is None:
        return " (n/a)"
    return f" ({style.format(interval[0])} to {style.format(interval[1])})"
