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
| 5b (done) | Experiments 1 and 3 below | Each run once, results reported whatever they show | $2.31 |
| 5c (done) | All-LLM table | Experiment 4 below | $3.37 |
| 6 (done) | Release | README with real results, diagram, demo GIF, hosted viewer | $0 |

Nothing that costs money runs before milestone 4b, and only after explicit approval.

Out of scope for v1: live human play, accounts, a database, a hosted backend, a second game.

## Experiments

Each plan was written before its results existed. Unless noted, they use Haiku 5.5 on 25 deals,
seeds 1000-1024.
An effect counts only if its 95% interval excludes zero. Anything else is "not detected", not "no
effect".

### 1. Do a calculator and notes help? Run on 2026-12-26

`+calc+notes` against plain, playing `trusting bluffer skeptical`. Main measure: the difference in
average score per deal. **Result: not detected**, +0.1 points (-1.2 to +1.5). See the
[lab notes](NOTES.md).

### 2. Does being free to lie help? Not run

Planned as `+honest` against plain. Dropped after experiment 1, where only 2-3% of Haiku's claims
were false: banning so few lies could not show a measurable effect.

### 3. Does Vesper's lie cause Haiku's wasted offers? Run on 2026-12-26

Experiment 1 suggested this question, so it needed its own test. Vesper always claims to want the
good that is worthless to her, and Haiku kept offering it. But Haiku might offer that good anyway.

- **Change:** `shrewd` (Hester) takes Vesper's seat. She plans the same trades but truthfully says
  which good she wants most. The deals and seats are the same as in experiment 1.
- **Main measure:** of plain Haiku's offers to that seat, the share that include the good worthless
  to its owner. With Vesper it was 155 of 207 (74.9%).
- **Prediction:** the share is clearly lower with Hester. If not, the lie is not the cause.

**Result: the lie is the cause.** The share fell to 25 of 138 (18.1%). Averaged by deal, the
difference is 45 points (26 to 62). Haiku's score did not detectably change.

### 4. When every trader is an LLM, does a bluffer profit? Run on 2026-12-26

Until now one LLM had played scripted bots. Here all four seats are Haiku 5.5. One is told to bluff
(`+bluff`) or must make only true claims (`+honest`). The other three are plain. New deals: 15, seeds
2000-2014, 120 matches.

- **Main measure:** the difference in that player's average score per deal, bluffing minus honest.
- **Check first:** the bluffer must actually bluff. If under 30% of its claims are false, this did
  not test lying, and that is the result.
- **Also reported:** how often the three plain Haikus lie to each other, and the table's total score,
  compared with the first experiment's tables.
- **Expected precision:** differences of roughly 2.5 points or more.
- **Prediction:** the bluffer steers the others' offers, as Vesper did, but gains little from it.

```bash
arena compare claude-haiku-5-5+bluff claude-haiku-5-5+honest \
  --against claude-haiku-5-5 claude-haiku-5-5 claude-haiku-5-5 \
  --deals 15 --seed 2000 --budget 5.50 --max-calls 12000 --out runs/exp4-bluff
```

**Result: no profit detected.** The bluffer scored 1.5 points less than the honest version (-3.1 to
+0.2). It did bluff: 59% of its claims were false. See the [lab notes](NOTES.md).
