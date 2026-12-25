"""Command line: play one match, run a tournament, or verify saved logs."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from .bots import BOTS
from .engine import SEATS
from .llm.budget import Budget, RunStopped
from .match import Record, play, write_log
from .roster import AGENTS, LLMRun, display_names, is_llm, is_paid, make_agent
from .tournament import (
    compare,
    complete_deals,
    default_jobs,
    format_leaderboard,
    leaderboard,
    run,
    run_llm,
    save_results,
    schedule,
    verify_all,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arena", description="Bluff Market for agents.")
    commands = parser.add_subparsers(dest="command", required=True)

    play_cmd = commands.add_parser("play", help="play one match")
    _add_agents(play_cmd)
    play_cmd.add_argument("--seed", type=int, default=1)
    play_cmd.add_argument("--out", type=Path, help="log path (default: runs/match-SEED.jsonl)")

    tour_cmd = commands.add_parser("tournament", help="play many deals from every seat")
    _add_agents(tour_cmd)
    tour_cmd.add_argument("--deals", type=_positive, default=100, help="4 matches each")
    tour_cmd.add_argument("--seed", type=int, default=0, help="seed of the first deal")
    tour_cmd.add_argument("--jobs", type=_positive, default=default_jobs())
    tour_cmd.add_argument("--out", type=Path, default=Path("runs/tournament"))

    compare_cmd = commands.add_parser("compare", help="test one bot against another, same deals")
    compare_cmd.add_argument("first", choices=sorted(BOTS))
    compare_cmd.add_argument("second", choices=sorted(BOTS))
    compare_cmd.add_argument("--against", choices=sorted(BOTS), default="trusting")
    compare_cmd.add_argument("--deals", type=_positive, default=300, help="8 matches each")
    compare_cmd.add_argument("--seed", type=int, default=0, help="seed of the first deal")
    compare_cmd.add_argument("--jobs", type=_positive, default=default_jobs())

    verify_cmd = commands.add_parser("verify", help="re-run saved logs and compare every event")
    verify_cmd.add_argument("path", type=Path, help="a log, or a tournament folder")
    verify_cmd.add_argument("--jobs", type=_positive, default=default_jobs())

    args = parser.parse_args(argv)
    if args.command == "play":
        llm = _llm_run(parser, args)
        try:
            agents = [
                make_agent(agent, seed=args.seed, seat=seat, llm=llm)
                for seat, agent in enumerate(args.agents)
            ]
            log = play(agents, args.agents, args.seed, names=display_names(args.agents))
        except RunStopped as error:
            print(f"Stopped before the match finished: {error}")
            _print_spending(args, llm)
            return 1
        path = args.out or Path("runs") / f"match-{args.seed}.jsonl"
        write_log(log, path)
        print(transcript(log))
        print(f"\nSaved {path}")
        _print_spending(args, llm)
        return 0

    if args.command == "tournament":
        if args.out.exists() and any(args.out.iterdir()):
            parser.error(f"{args.out} is not empty; choose another folder with --out")
        llm = _llm_run(parser, args)
        fixtures, logs = schedule(args.agents, args.deals, args.seed), args.out / "logs"
        if llm:
            played, stopped = run_llm(fixtures, logs, args.jobs, llm)
            if stopped:
                print(f"Stopped early: {stopped}")
        else:
            played = run(fixtures, logs, args.jobs)
        matches = complete_deals(played)
        rows = leaderboard(matches)
        save_results(args.out / "results.json", matches, rows, llm and llm.budget.report())
        if not matches:
            print(f"No deal was completed. {len(played)} finished match logs are in {logs}")
            _print_spending(args, llm)
            return 1
        trades = sum(match["trades"] for match in matches) / len(matches)
        print(format_leaderboard(rows))
        deals = len(matches) // SEATS
        print(f"\n{len(matches)} matches over {deals} deals, {trades:.1f} trades per match")
        print(f"Saved {args.out}")
        _print_spending(args, llm)
        return 0

    if args.command == "compare":
        result = compare(
            args.first,
            args.second,
            args.against,
            deals=args.deals,
            first_seed=args.seed,
            jobs=args.jobs,
        )
        print(f"Win rate against three {args.against} bots, over {args.deals} deals")
        for name, rate in zip((args.first, args.second), result.win_rates, strict=True):
            print(f"  {name:<12}{rate:.1%}")
        interval = "too little data for an interval"
        if result.interval:
            interval = "95% interval {:+.1%} to {:+.1%}".format(*result.interval)
        print(f"  {'difference':<12}{result.difference:+.1%} ({interval})")
        return 0

    paths = sorted(args.path.rglob("*.jsonl")) if args.path.is_dir() else [args.path]
    if not paths:
        parser.error(f"no logs in {args.path}")
    try:
        verify_all(paths, min(args.jobs, len(paths)))
    except (OSError, ValueError) as error:
        print(f"FAILED: {error}")
        return 1
    print(f"OK: every event matches in {len(paths)} log(s)")
    return 0


def _add_agents(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--agents",
        nargs=SEATS,
        choices=AGENTS,
        default=["bluffer", "trusting", "skeptical", "random"],
        metavar="AGENT",
        help=f"four of: {', '.join(AGENTS)} (repeats allowed)",
    )
    command.add_argument("--budget", type=float, help="most to spend, in dollars (LLMs only)")
    command.add_argument("--max-calls", type=_positive, default=2000, help="most LLM calls")


def _llm_run(parser: argparse.ArgumentParser, args: argparse.Namespace) -> LLMRun | None:
    if not any(map(is_llm, args.agents)):
        return None
    if args.budget is None and any(map(is_paid, args.agents)):
        parser.error("real models cost money: set the most to spend with --budget")
    budget = float("inf") if args.budget is None else args.budget
    llm = LLMRun(Budget(budget, args.max_calls))
    try:
        llm.connect(args.agents)
    except RunStopped as error:
        parser.error(str(error))
    return llm


def _print_spending(args: argparse.Namespace, llm: LLMRun | None) -> None:
    if llm:
        kind = "Spent" if any(map(is_paid, args.agents)) else "Forecast only, nothing spent:"
        print(f"{kind} ${llm.budget.spent_usd:.4f} over {llm.budget.calls} calls")


def _positive(text: str) -> int:
    if (value := int(text)) < 1:
        raise argparse.ArgumentTypeError("must be at least 1")
    return value


def transcript(log: Sequence[Record]) -> str:
    """The all-seeing account of a match, with lies marked."""
    header = log[0]
    who = [agent["name"] for agent in header["agents"]]
    lines = [f"Bluff Market, seed {header['seed']}"]
    for seat, name in enumerate(who):
        held, worth = _goods(header["holdings"][seat]), header["values"][seat]
        lines.append(f"  {name:<20} holds {held}; values {_goods(worth)}")

    current_round = 0
    for record in log[1:]:
        if record["round"] != current_round:
            current_round = record["round"]
            lines.append(f"\nRound {current_round}")
        if record["record"] == "decision":
            if record["rejected"]:
                reason = record["rejected"]["reason"]
                lines.append(f"  {who[record['seat']]} loses the turn: {reason}")
            if record["llm"] and record["llm"]["aside"]:
                lines.append(f"  ({who[record['seat']]}, aside: {record['llm']['aside']})")
            continue
        data = record["data"]
        match record["type"]:
            case "message":
                said = f' "{data["text"]}"' if data["text"] else ""
                claim = f" [claims: {_claim(data['claim'])}]" if data["claim"] else ""
                lines.append(f"  {who[data['seat']]}:{said}{claim}")
            case "claim_checked":
                if not data["true"]:
                    lines[-1] += "  <- LIE"
            case "trade" | "trade_failed" | "offer_declined" as kind:
                label = {"trade": "TRADE", "trade_failed": "failed"}.get(kind, "declined")
                lines.append(
                    f"  {label:<8} {who[data['from']]} gives {_goods(data['give'])}"
                    f" to {who[data['to']]} for {_goods(data['want'])}"
                )
            case "game_over":
                lines.append("\nFinal scores")
                for seat in sorted(range(SEATS), key=lambda s: -data["scores"][s]):
                    mark = "  winner" if seat in data["winners"] else ""
                    lines.append(f"  {who[seat]:<20} {data['scores'][seat]:>3}{mark}")
    return "\n".join(lines)


def _goods(units: dict[str, int]) -> str:
    return ", ".join(f"{n} {good}" for good, n in units.items()) or "nothing"


def _claim(claim: dict) -> str:
    if claim["kind"] == "wants":
        return f"{'wants' if claim['wanted'] else 'does not want'} {claim['good']}"
    return f"holds {claim['comparison'].replace('_', ' ')} {claim['count']} {claim['good']}"


if __name__ == "__main__":
    raise SystemExit(main())
