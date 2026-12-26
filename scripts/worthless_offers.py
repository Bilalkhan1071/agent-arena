"""How often does a player offer one opponent the good that is worthless to them?

    python scripts/worthless_offers.py FOLDER:OPPONENT [FOLDER:OPPONENT] [--player ID]

With two folders of logs from the same deals, also gives the difference (first minus second), with
a 95% interval from resampling deals.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import mean

from agent_arena.match import read_log, verify
from agent_arena.model import GOODS
from agent_arena.tournament import bootstrap_interval


def count(folder: Path, player: str, opponent: str) -> dict[int, list[bool]]:
    """For each deal, whether each offer to the opponent included their worthless good."""
    paths = sorted(folder.rglob("*.jsonl"))
    if not paths:
        raise SystemExit(f"no logs in {folder}")
    deals = defaultdict(list)
    for path in paths:
        log = read_log(path)
        verify(log)
        ids = [agent["id"] for agent in log[0]["agents"]]
        if ids.count(player) != 1 or ids.count(opponent) != 1:
            raise SystemExit(f"{path}: needs exactly one {player} and one {opponent}")
        me, them = ids.index(player), ids.index(opponent)
        (worthless,) = (good for good in GOODS if not log[0]["values"][them].get(good))
        for record in log:
            if record.get("type") == "offer":
                offer = record["data"]
                if (offer["from"], offer["to"]) == (me, them):
                    deals[log[0]["seed"]].append(worthless in offer["give"])
    return deals


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("sources", nargs="+", metavar="FOLDER:OPPONENT")
    parser.add_argument("--player", default="claude-haiku-5-5")
    args = parser.parse_args()
    if len(args.sources) > 2:
        parser.error("give one or two sources")

    results = []
    for source in args.sources:
        folder, _, opponent = source.rpartition(":")
        deals = count(Path(folder), args.player, opponent)
        offers = [offer for deal in deals.values() for offer in deal]
        if not offers:
            raise SystemExit(f"{folder}: no offers to {opponent}")
        print(f"{opponent:<12}{sum(offers)} of {len(offers)} offers ({mean(offers):.1%})")
        results.append(deals)

    if len(results) == 2:
        first, second = results
        shared = sorted(first.keys() & second.keys())
        gaps = [mean(first[deal]) - mean(second[deal]) for deal in shared]
        interval = bootstrap_interval(gaps)
        ends = "{:+.1%} to {:+.1%}".format(*interval) if interval else "not available"
        print(f"difference  {mean(gaps):+.1%} per deal, over {len(gaps)} deals (95%: {ends})")


if __name__ == "__main__":
    main()
