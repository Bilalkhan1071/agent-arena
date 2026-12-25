"""Run many matches and rank the agents.

Each deal is played four times, with the agents rotated so that each plays every hand once. Those
four matches share their luck, so uncertainty is calculated over deals, not matches.
"""

from __future__ import annotations

import json
import os
import random
from collections.abc import Sequence
from concurrent.futures import CancelledError, ProcessPoolExecutor, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from functools import partial
from pathlib import Path
from statistics import mean
from typing import Any

from .engine import SEATS
from .llm.budget import RunStopped
from .match import Record, play, read_log, verify, write_log
from .roster import LLMRun, display_names, make_agent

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
    invalid_rate: float  # share of replies that were not a legal action
    forfeit_rate: float  # share of decisions lost after every attempt failed
    lie_rate: float | None
    calls: int
    tokens: int
    cost_usd: float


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


def run_llm(
    fixtures: Sequence[Fixture], out: Path | None, jobs: int, llm: LLMRun
) -> tuple[list[Record], str | None]:
    """Like `run`, in threads that share one budget.

    Returns the matches that finished, and why the run stopped early, if it did.
    """
    matches, stopped = [], None
    with ThreadPoolExecutor(jobs) as pool:
        futures = [pool.submit(_play_fixture, fixture, out, llm) for fixture in fixtures]
        for future in futures:
            try:
                matches.append(future.result())
            except RunStopped as error:
                stopped = str(error)
                for other in futures:
                    other.cancel()
            except CancelledError:
                pass
            except BaseException:
                llm.budget.stop("another match crashed")
                raise
    return matches, stopped


def complete_deals(matches: Sequence[Record]) -> list[Record]:
    """Drop deals that were cut short, since not every agent played every hand in them."""
    seeds = [match["seed"] for match in matches]
    return [match for match in matches if seeds.count(match["seed"]) == SEATS]


def verify_all(paths: Sequence[Path], jobs: int) -> None:
    _map(_verify_file, paths, jobs)


def _map(work, items: Sequence, jobs: int) -> list:
    if jobs == 1:
        return [work(item) for item in items]
    with ProcessPoolExecutor(jobs) as pool:
        return list(pool.map(work, items, chunksize=max(1, len(items) // (jobs * 8))))


def _play_fixture(fixture: Fixture, out: Path | None, llm: LLMRun | None = None) -> Record:
    ids = fixture.agents
    agents = [make_agent(a, seed=fixture.seed, seat=seat, llm=llm) for seat, a in enumerate(ids)]
    log = play(agents, ids, fixture.seed, names=display_names(ids))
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
    counts = ("decisions", "forfeits", "replies", "invalid", "claims", "lies", "calls", "tokens")
    seats = {name: [0] * SEATS for name in (*counts, "cost_usd")}
    trades = 0
    for record in log[1:]:
        if record["record"] == "decision":
            seat, llm = record["seat"], record["llm"]
            lost = record["rejected"] is not None
            seats["decisions"][seat] += 1
            seats["forfeits"][seat] += lost
            if llm is None:
                seats["replies"][seat] += 1
                seats["invalid"][seat] += lost
            else:
                seats["replies"][seat] += llm["calls"] - len(llm["failures"])
                seats["invalid"][seat] += len(llm["invalid"])
                seats["calls"][seat] += llm["calls"]
                seats["tokens"][seat] += llm["input_tokens"] + llm["output_tokens"]
                seats["cost_usd"][seat] += llm["cost_usd"]
        elif record["type"] == "claim_checked":
            seats["claims"][record["data"]["seat"]] += 1
            seats["lies"][record["data"]["seat"]] += not record["data"]["true"]
        elif record["type"] == "trade":
            trades += 1
    result = log[-1]["data"]
    winners = result["winners"]
    return {
        "agents": [agent["id"] for agent in log[0]["agents"]],
        "scores": result["scores"],
        "wins": [(seat in winners) / len(winners) for seat in range(SEATS)],
        "trades": trades,
        **seats,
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
                invalid_rate=total("invalid") / total("replies") if total("replies") else 0.0,
                forfeit_rate=total("forfeits") / total("decisions"),
                lie_rate=total("lies") / total("claims") if total("claims") else None,
                calls=total("calls"),
                tokens=total("tokens"),
                cost_usd=total("cost_usd"),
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


def save_results(
    path: Path, matches: Sequence[Record], rows: Sequence[Row], spending: Record | None = None
) -> None:
    results: dict[str, Any] = {
        "spending": spending,
        "leaderboard": [asdict(row) for row in rows],
        "matches": matches,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")


def format_leaderboard(rows: Sequence[Row]) -> str:
    width = max([12, *(len(row.agent) + 2 for row in rows)])
    lines = [
        f"{'agent':<{width}}{'matches':>8}  {'win rate (95% interval)':<26}"
        f"{'avg score (95% interval)':<26}{'invalid':>8}{'lies':>7}{'cost/match':>12}"
    ]
    for row in rows:
        win = f"{row.win_rate:.1%}" + _interval(row.win_rate_interval, "{:.1%}")
        points = f"{row.score:.1f}" + _interval(row.score_interval, "{:.1f}")
        cost = f"${row.cost_usd / row.matches:.4f}" if row.calls else "-"
        lies = "-" if row.lie_rate is None else f"{row.lie_rate:.0%}"
        lines.append(
            f"{row.agent:<{width}}{row.matches:>8}  {win:<26}{points:<26}"
            f"{row.invalid_rate:>8.1%}{lies:>7}{cost:>12}"
        )
    return "\n".join(lines)


def _interval(interval: Interval | None, style: str) -> str:
    if interval is None:
        return " (n/a)"
    return f" ({style.format(interval[0])} to {style.format(interval[1])})"
