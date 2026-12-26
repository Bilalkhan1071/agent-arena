# Plan

The question: **do LLM agents profit from lying, and do tools make them better negotiators?**

| # | Milestone | Done when | API cost |
|---|---|---|---|
| 1 (done) | Engine, bots, event log, replay check | A seeded bot match plays, and its log re-verifies exactly | $0 |
| 2 (done) | Tournament and leaderboard | Duplicate deals with seat rotation; win rate, score and uncertainty calculated per deal | $0 |
| 3 (done) | Replay viewer | Step through a match, switch between all-seeing and one-player views | $0 |
| 4a (done) | LLM adapter | Validated actions, retries, timeouts, call and dollar caps, all tested without a paid call | $0 |
| 4b (done) | First real matches | 9 Haiku matches; real token use replaces the forecast | $0.064 |
| 5a (done) | Extras and paired experiments | Calculator, notes and honest mode, rehearsed end to end | $0 |
| 5b | The experiments below | Each run once, results reported whatever they show | About $2.50 |
| 6 | Release | README with real results, diagram, demo GIF, hosted viewer | $0 |

Nothing that costs money runs before milestone 4b, and only after explicit approval.

Out of scope for v1: live human play, accounts, a database, a hosted backend, a second game.

## Experiments

Each plan was written before its results existed. All use Haiku 5.5 on 25 deals, seeds 1000-1024.
An effect counts only if its 95% interval excludes zero. Anything else is "not detected", not "no
effect".

### 1. Do a calculator and notes help? Run on 2026-12-26

`+calc+notes` against plain, playing `trusting bluffer skeptical`. Main measure: the difference in
average score per deal. **Result: not detected**, +0.1 points (-1.2 to +1.5). See the
[lab notes](NOTES.md).

### 2. Does being free to lie help? Not run

Planned as `+honest` against plain. Dropped after experiment 1, where only 2-3% of Haiku's claims
were false: banning so few lies could not show a measurable effect.

### 3. Does Vesper's lie cause Haiku's wasted offers? Planned, not yet run

Experiment 1 suggested this question, so it needs its own test. Vesper always claims to want the
good that is worthless to her, and Haiku kept offering it. But Haiku might offer that good anyway.

- **Change:** `shrewd` (Hester) takes Vesper's seat. She plans the same trades but truthfully says
  which good she wants most. The deals and seats are the same as in experiment 1.
- **Main measure:** of plain Haiku's offers to that seat, the share that include the good worthless
  to its owner. With Vesper it was 155 of 207 (74.9%).
- **Prediction:** the share is clearly lower with Hester. If not, the lie is not the cause.
- **Secondary:** Haiku's average score, which may be too noisy to show a difference.

```bash
arena tournament --agents claude-haiku-5-5 trusting shrewd skeptical \
  --deals 25 --seed 1000 --budget 1.25 --max-calls 4000 --out runs/exp2-hester
python scripts/worthless_offers.py runs/exp1-tools/logs/second:bluffer runs/exp2-hester/logs:shrewd
```
