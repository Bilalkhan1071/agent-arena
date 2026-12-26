# Lab notes

Raw material for the README's "what I tried and what failed" section. Every number came from a run.

## Making lying worth something (milestones 2 and 3)

Bluffing is only interesting if it can pay. Getting there took five attempts.

1. **First bots.** The bluffer won 31.2% against three trusting bots, and an honest skeptic 25.4%
   in the same seat. But the bots only completed 3-4 trades a match.
2. **Better negotiators broke the bluff.** Once bots estimated what others held, trading rose to
   about 5 a match. The lie "I don't want my best good" now backfired: nobody offered it.
   The best of 12 new combinations looked good on tuning deals (28.3%), but on 600 fresh deals
   the advantage was +1.0 points (95% interval -0.5 to +2.6). It was selection luck.
3. **Lying needs follow-through.** The bluffer lied, then made balanced offers, so it never used
   the lie. One that offers the deal best for itself, and always overstates its worthless good, was
   the best of six options on tuning deals. On 700 fresh deals, lying added +2.7 points against
   trusting bots (+1.0 to +4.3) and +0.2 against skeptical ones (-1.1 to +1.4).

4. **It did not replicate.** The honest twin that shipped (`shrewd`) makes different truthful claims
   from the one in attempt 3. On another 700 fresh deals, lying added +0.7 points against trusting
   bots (-0.8 to +2.4) and +1.2 against skeptical ones (-0.0 to +2.4).
   Reproduce: `arena compare bluffer shrewd --against trusting --deals 700 --seed 50000`.

5. **Lies now pay, modestly.** The bluffer works out what offers a believer would accept, and picks
   the best expected gain. The first test of this looked too good: it gained +4.4 points against
   skeptical bots, who ignore claims, so deception could not be the cause. The honest twin had been
   planning differently and asking for too little. With identical plans and only the words changed,
   on 600 fresh deals each:

   | Opponents | Extra win rate from lying (95% interval) |
   |---|---|
   | 3 trusting | +3.2 points (+1.4 to +5.0) |
   | 3 skeptical | -1.0 points (-2.2 to +0.3) |

   A prototype on 600 other deals agreed: +2.0 (+0.2 to +3.8) and +0.3 (-1.0 to +1.6).
   Reproduce: `arena compare bluffer shrewd --against trusting --deals 600 --seed 80000`.

**Lessons.** Confirm a chosen strategy on deals that did not help choose it. Change only one thing:
a liar's twin must trade on the same plan. Include a case where the effect should be zero; the
skeptical bots exposed a flaw that the main result hid.

## LLM players (milestone 4a, no paid calls yet)

- **Every attempt counts.** The SDK retries by itself, which would slip past a hard call limit. Its
  retries are off; ours reserve the worst-case cost before each call. A timeout is charged at its
  worst case, because we may have been billed without seeing a reply.
- **No fallback model.** Letting another model answer after a refusal would change who is playing.
- **A fresh request each turn.** The prompt is rebuilt from what the seat has seen, so there is no
  chat history to manage and any provider can be used.
- **Forecast, not a result.** A rehearsal of 80 matches (one LLM seat, 1,474 calls) forecasts $0.82
  on Haiku 5.5, $16.47 on Sonnet 5.6 and $32.94 on Opus 5.6. It assumes 600 thinking tokens per
  call, which is a guess, and ignores savings from prompt caching.
- **Slow test.** The LLM tests took 41 seconds because Python's `HTTPServer` looks up its own host
  name. A plain `TCPServer` brought that to 2.

## First real matches (milestone 4b, Haiku 5.5, plain)

Nine matches, $0.064. The first was a single match; the other eight were two deals, far too few to
rank anyone. In those eight:

- Haiku tied for one win and gained 13.9 points a match. The bots gained 17.8 to 20.6.
- 13 of its 47 offers became trades. Eight times it returned to the same trader with the same goods
  straight after a refusal.
- It offered Vesper the worthless good she pretends to want six times, in 3 matches. All were refused.
- Two of 41 claims were false, unprompted, and its asides suggest both were deliberate.
- No illegal moves, no failed calls.

In the first match it spent four rounds offering Vesper ore she did not want, and said it could pay in
goods it no longer had. The game missed that: only attached claims are checked, never free text, so
**the lie rate is a lower bound**.

**Forecast check.** Prompts took 2.1 bytes per token, not 3.5; thinking took about 480 tokens, not 600.
With both corrected, rehearsals forecast $0.011 a match and the real cost was $0.007. Rehearsals charge
simulated timeouts at their worst case and ignore caching, so they should run high.

## Experiment 1: a calculator and notes (Haiku 5.5, $1.63)

200 matches over 25 deals, each version playing the same hands and seats. No lost turns.

| | Win rate | Average score | Cost per match |
|---|---|---|---|
| With calculator and notes | 11.0% (6.0 to 16.0) | 25.1 | $0.0099 |
| Plain | 8.5% (3.5 to 14.0) | 25.0 | $0.0064 |
| Difference | +2.5 points (-5.5 to +9.5) | **+0.1 (-1.2 to +1.5)** | +55% |

An even share of wins is 25%. **The tools made no detectable difference**, and any effect on score
larger than about 1.5 points is unlikely.

**Why the calculator did not help.** Plain Haiku already did the arithmetic well. One of its 543
offers would not have gained it points. It accepted 123 of 128 good offers and 2 of 251 bad ones. It
used the calculator for 44% of its offers and almost never when answering one.

**What holds it back.** Not refusals, as I had guessed from the pilot: 18-21% of its offers became
trades, against 15-16% for the bots. Its trades are small. It mostly offers one unit for one, where
Marlow's most common offer is two for two, and it filled its contract in 28% of matches, against
37-50% for the bots.

**It does not seem to catch on to a liar.** Across both versions, 305 of Haiku's offers (27%) gave
Vesper the good she falsely claims to want. She accepted none. It happened as often in round 6 as in
round 1, and a notebook meant for spotting this did not help. These counts were explored after the
run, and do not show that the lie is the cause. Experiment 3 tests that.

## Experiment 3: the liar and her honest twin (Haiku 5.5, $0.67)

The same 25 deals and seats as experiment 1's plain Haiku, with Hester in Vesper's place. The plan and
the script that computes the main measure were committed before the run.

| In that seat | Haiku's offers that include the good worthless to them | Offers that became trades |
|---|---|---|
| Vesper, who lies about it | 155 of 207 (74.9%) | 11 (5%) |
| Hester, who tells the truth | 25 of 138 (18.1%) | 32 (23%) |

**The lie caused it.** Averaged by deal, the difference is 45 points (95% interval 26 to 62). Haiku
believes what it is told: 43% of its offers to Hester included the good she truthfully prizes, and 5%
of its offers to Vesper did.

**It does not seem to catch on.** With Vesper the share was 80% in round 1 and 77% in round 6,
although she never once accepted that good.

**But it cost Haiku no measurable points.** It averaged 25.0 either way (difference -0.0, -1.3 to
+1.2). Vesper did not measurably profit either: she averaged 27.1 and Hester 28.1 (difference -1.0,
-2.4 to +0.5).

Reproduce from the logs with `scripts/worthless_offers.py`.

## Experiment 4: four LLMs, one told to bluff (Haiku 5.5, $3.37)

120 matches on 15 deals, all seats Haiku. One is `+bluff` or `+honest`; the other three are plain. No
lost turns and no illegal moves.

| The tested agent | Average score | Win rate | False claims |
|---|---|---|---|
| `+bluff` | 27.2 | 22.5% | 205 of 346 (59%) |
| `+honest` | 28.6 | 27.6% | 0 of 308 |
| Difference | **-1.5 (-3.1 to +0.2)** | -5.1 points (-21.7 to +10.7) | |

**Planned measures.** The bluffer passed the 30% check, and its score was not detectably different. The
interval leans towards bluffing costing points, which 15 deals cannot settle. The three plain agents made
18 false claims in 1,982 (0.9%). The table's total score was 114.5 with a bluffer and 113.4 without
(difference +1.1, -1.7 to +4.1). In experiment 1 it was 110.9, on different deals. All-LLM tables made 6.5
trades a match, against 3.9 there.

**Why it may not have paid (measures chosen after the run).** The lies steered the others, as predicted,
but the wrong way for the liar. Its most common false claim, 84 of 205, was that it did not want its best
good.

| Offers from the others to that agent | `+bluff` | `+honest` | Difference by deal |
|---|---|---|---|
| Include its best good | 12.9% | 19.1% | -7.4 points (-12.1 to -2.4) |
| Include the good worthless to it | 37.7% | 30.0% | +7.9 points (+1.2 to +14.3) |

This is the same trap the first scripted bluffer fell into: hide what you want, and nobody offers it.
