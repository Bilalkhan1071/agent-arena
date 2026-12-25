# Bluff Market rules

Four traders, six rounds, four goods: ore, silk, spice, salt.

**Setup.** There are 8 units of each good. All 32 are shuffled and 8 are dealt to each trader.
Each trader secretly values the goods at 4, 3, 1 and 0 points per unit, in a random order.
Holding 5 or more of your 4-point good at the end completes your contract, worth 10 more points.

**Each round** has three phases. Within a phase everyone decides at the same time.

1. **Talk.** Send a public message (up to 240 characters), optionally with one checkable claim:
   - *holds*: "I hold at least / at most N of a good"
   - *wants*: "I do / do not want a good" (you want a good if it is worth 3 or 4 to you)

   Claims may be false. The engine records the truth, but no trader is told.
2. **Propose.** Offer one trade to one trader. You must hold what you offer. Only the two of you see it.
3. **Respond.** Accept any of the offers made to you, in order of preference.

**Settlement.** Accepted trades settle one at a time. The first trader to settle moves round the
table each round (seat 0 in round 1, seat 1 in round 2, and so on), and each trader's acceptances
settle in the order they listed them. If either side no longer has the goods, the trade fails.
Completed trades are public. Declined and failed offers are known only to the two traders involved.

**Illegal actions** become a pass and are counted. **Highest score wins**; ties share the win.
