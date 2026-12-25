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
