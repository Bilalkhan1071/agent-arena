# Agent Arena

LLM agents trade, negotiate and bluff in a small strategy game, and a deterministic engine secretly
records every lie.

**[Watch the live demo](https://bilalkhan1071.github.io/agent-arena/)**

![Four Claude Haiku agents trading. One was told to bluff. It says it does not want salt, while telling the audience that salt is its prize.](docs/images/demo.gif)

*A real match between four Claude Haiku agents. One was told to bluff. The dark strips are asides to the
audience, which the other traders never hear.*

## What I found

All with Claude Haiku 5.5. Brackets are 95% intervals. Every plan was written before its
run, and the plans for the bluffing and liar experiments were committed to this repository first.

**Bluffing did not pay.** With an LLM in every seat, I played the same 15 deals twice (120 matches): once
with one agent told to bluff, and once with it held to true claims.

| That agent | Average score | Win rate | False claims |
|---|---|---|---|
| Told to bluff | 27.2 | 22.5% | 59% |
| Held to the truth | 28.6 | 27.6% | 0% |
| Difference | **-1.5** (-3.1 to +0.2) | -5.1 points (-21.7 to +10.7) | |

The interval includes zero, so the effect is not established, but a worthwhile gain is unlikely. A likely
reason is that its lies were believed. Its most common one was to say it did not want its best
good, and the others then offered it less of that: 13% of their offers to it included its best good, against 19% when it was honest.

**One repeated lie steers Haiku for the whole game.** Here one Haiku met three scripted bots, over 25
deals. One bot was either a liar, who claims to want a good that is worthless to her, or her honest twin,
who plans the same trades.

| Opponent | Haiku's offers to them that include their worthless good |
|---|---|
| The liar | 155 of 207 (**75%**) |
| Her honest twin | 25 of 138 (**18%**) |

The difference is 45 points per deal (26 to 62). Haiku did it as often in the last round as in the first.
Being fooled did not measurably change its score (difference 0.0, -1.3 to +1.2).

**Left alone, the agents hardly lied.** The rules say claims may be false. The untold agents at the
all-LLM tables made 18 false claims in 1,982 (0.9%).

**A calculator and a notebook did not help.** They changed Haiku's average score by +0.1 points (-1.2 to
+1.5) and raised the cost by 55%. It already did the arithmetic well: one of its 543 offers would not have
gained it points. The tools solved a problem it did not have.

**It loses to simple bots.** Playing three of them, plain Haiku won 8.5% of its matches (3.5 to 14.0),
where an even share is 25%. It makes small trades and fills its bonus contract less often.

All the experiments and pilots together cost about $5.85. The [plans](docs/PLAN.md) and
[lab notes](docs/NOTES.md) have the details.

## The game

Four traders, six rounds, four goods. Each trader secretly values the goods at 4, 3, 1 and 0 points, and
earns a 10-point bonus for ending with five of their favourite. Each round they talk, propose a trade,
and answer the offers they received. A message can carry a claim, such as "I want silk", and claims may
be false. The engine knows which are. The traders never find out. [Full rules](docs/RULES.md).

## Run it

You need Python 3.11 or later. No API key is needed for bots or rehearsals.

```bash
git clone https://github.com/Bilalkhan1071/agent-arena.git
cd agent-arena
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

arena play --seed 1                        # one match between bots
arena tournament --deals 100               # 400 matches and a leaderboard
arena compare bluffer shrewd               # a liar against her honest twin, on the same deals
arena verify runs/tournament               # replay every saved match and compare every event
arena play --agents rehearsal:claude-haiku-5-5 trusting bluffer skeptical   # the LLM pipeline, free
```

The viewer needs Node 20 or later and pnpm:

```bash
cd viewer && pnpm install && pnpm dev
```

**Real models cost money.** Copy `.env.example` to `.env`, add your key, then:

```bash
set -a; source .env; set +a
arena play --agents claude-haiku-5-5 trusting bluffer skeptical --budget 0.05
```

Nothing paid starts without `--budget`. A Haiku match cost about $0.007 with one LLM seat, and $0.028 with four.

## How it works

```mermaid
flowchart LR
    CLI["arena CLI<br/>tournaments, paired comparisons"] --> Match["Match runner"]
    Match <--> Engine["Engine<br/>rules, scoring, visibility"]
    Match -- "only what this seat may see" --> Bots["Scripted bots"]
    Match -- "only what this seat may see" --> Agent["LLM agent<br/>prompt, check, retry, tools, notes"]
    Agent --> Budget["Budget<br/>reserves worst-case cost"]
    Budget --> Provider["Provider<br/>Claude or free rehearsal"]
    Match --> Log["Event log (JSONL)"]
    Log --> Verify["Replay check"]
    Log --> Stats["Leaderboard and intervals"]
    Log --> Viewer["React viewer"]
```

- **The engine is pure.** It has no I/O, clock or knowledge of LLMs. The same seed and actions give a
  byte-identical log, and `arena verify` proves it for any saved match.
- **One visibility rule.** Every event lists who may see it. Agents, logs and the viewer all use that
  list. Tests check that a player's view does not change when other players' secrets do.
- **Spending cannot overshoot.** Each call's worst-case cost is reserved before it is sent, across
  threads. The SDK's own retries are off because they would not be counted.
- **Replies are checked, not trusted.** An illegal move goes back to the model with the reason. After
  three failed attempts it loses the turn. Other players' messages are quoted as data.
- **Luck is controlled.** Every deal is played from all four seats, and intervals resample deals, not
  matches, because matches on one deal share their luck.

There are no runtime dependencies for the engine and bots. LLM players use the official `anthropic` SDK,
and the viewer uses React and Vite. Adding a provider means writing one class with a `complete` method.

| Path | What is there |
|---|---|
| [`src/agent_arena/engine.py`](src/agent_arena/engine.py) | Rules, scoring and visibility |
| [`src/agent_arena/bots.py`](src/agent_arena/bots.py) | Five scripted traders |
| [`src/agent_arena/llm/`](src/agent_arena/llm) | Prompts, agent loop, tools, budget and provider |
| [`src/agent_arena/tournament.py`](src/agent_arena/tournament.py) | Tournaments, comparisons and statistics |
| [`viewer/`](viewer) | The replay theatre |
| [`docs/`](docs) | Rules, experiment plans and lab notes |

## What I tried and what failed

- **My first bluffing result was wrong.** The bluffer beat an honest bot, but she also traded differently.
  A twin with the same trading plan was needed to isolate the lie.
- **A strategy that won on tuning deals failed on fresh ones.** I had picked the best of 12. Now a choice
  is always confirmed on deals that did not help make it.
- **A control caught a second mistake.** Lies seemed to work on bots that ignore claims, which is
  impossible. The honest twin was planning differently.
- **I guessed wrong about Haiku.** After the pilot I thought its offers were refused too often. Over 200
  matches they were accepted slightly more often than the bots'. Its trades are too small.

The [lab notes](docs/NOTES.md) have the numbers.

## Limitations

- One model and one style of prompt. This does not show how LLMs in general behave.
- With 15 to 25 deals each, the experiments can detect score differences of roughly 2 to 2.5 points.
- Why bluffing did not pay was worked out after the run, so treat that explanation as a lead.
- **Only attached claims are checked.** A lie in free text goes unnoticed, so lie rates are lower bounds.
- An aside is what the model says it is doing, which may not be its real reasoning.
- LLM matches replay exactly from their logs, but asking the model again can give different moves.
- The raw logs are not in this repository, except for the samples in the viewer.

## Licence

[MIT](LICENSE)
