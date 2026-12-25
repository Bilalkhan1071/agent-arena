# Plan

The question: **do LLM agents profit from lying, and do tools make them better negotiators?**

| # | Milestone | Done when | API cost |
|---|---|---|---|
| 1 (done) | Engine, bots, event log, replay check | A seeded bot match plays, and its log re-verifies exactly | $0 |
| 2 (done) | Tournament and leaderboard | Duplicate deals with seat rotation; win rate, score and uncertainty calculated per deal | $0 |
| 3 (done) | Replay viewer | Step through a match, switch between all-seeing and one-player views | $0 |
| 4a (done) | LLM adapter | Validated actions, retries, timeouts, call and dollar caps, all tested without a paid call | $0 |
| 4b | First real matches | A few capped matches; real token use replaces the forecast | Under $0.25 |
| 5 | Tool-using agent and experiments | Plain vs. tool-using agent, bluffing on vs. off | Most of the budget |
| 6 | Release | README with real results, diagram, demo GIF, hosted viewer | $0 |

Nothing that costs money runs before milestone 4b, and only after explicit approval.

Out of scope for v1: live human play, accounts, a database, a hosted backend, a second game.
