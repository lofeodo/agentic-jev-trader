# Bets are halved and the cut-off is 0.6

The first year-long build-up sim (the sim whose records become the agent's memory) lost its whole pretend $10,000 by day 268 of 365. The trades lost $143 before costs; fees and slippage (getting a slightly worse price than the one seen) took $9,845, because the agent traded about six times a day with up to twice the account. Three 30-day trials compared ways to slow that (`docs/build-up-settings.md`). Decided by the developer on 2026-12-01:

- The five bet sizes are 10, 20, 40, 60 and 100% of account value (they were 20, 40, 80, 120 and 200%). On $10,000 the largest bet is $10,000.
- The most held in one position, and in all of them together, is the account's value (it was twice that). Buying no longer needs a loan.
- The cut-off is 0.6 (it was 0.5): how sure Jev must be for a full evaluation of a new trade, and for a position review of an open one. The same number governs both.

This sets aside, for the cut-off, what ADR 0014 and ADR 0015 say against raising it (tuned on one day; left out of version 1 by the spec): the trials changed it on one month, with the wordings those two records chose. Both wordings stand. It also reopens the settings freeze (#120); the spec's own numbers stay as it states them.

## Considered Options

- **Quarter bets, cut-off 0.5.** Costs fell as much as with half bets and 0.6, but the agent still opened 169 trades in 30 days, against 86, and ended $183 lower.
- **The old bets, cut-off 0.75.** Ended highest ($9,599) by doing almost nothing: 7 trades in 30 days, too few records to remember.
- **Quarter bets, cut-off 0.6.** Not tried; the developer chose the half bets, which swing more.

## Consequences

- The agent still does not cover its costs: $10,000 would be about $4,400 after 8 months like the trial's month.
- With the cut-off at 0.6 an open position is reviewed less often, so fewer are closed by Jev. In the trial 42 of 86 were, against 90 of 172 in the old settings' month.
- Jev's reading version changes (from 897d78bcb9f6 to 43980391a6a0), so a sim started on the old settings cannot be resumed.
- The recorded-answer tests keep the settings their answers were saved under.
- Records made from here on are of an agent that bets differently from sim 837's.
