# Settings trials before the second build-up

Why the agent's bets were halved and its cut-off raised to 0.6: the first one-year build-up sim
(the sim whose records become the agent's memory) lost its whole account, and three short trials
compared ways to stop that. Everything here is pretend money except the "real money" lines. The
sims are on dataset 1, with Jev (the decision model) alone, no memory, starting from $10,000.
Reports as posted: [the year](https://github.com/lofeodo/agentic-jev-trader/issues/122#issuecomment-7293800989),
[the trials](https://github.com/lofeodo/agentic-jev-trader/issues/122#issuecomment-7314044587).

**Decided by the developer on 2026-12-01: settings A** (half bets, cut-off 0.6). It reopens the
settings freeze of [#120](https://github.com/lofeodo/agentic-jev-trader/issues/120).

## Words used

- **Bet sizes:** the five amounts Jev chooses among, as shares of the account. 20% of $10,000 is a
  $2,000 bet; 200% is $20,000, half of it borrowed.
- **Cut-off:** how sure Jev must be before a full evaluation (the thorough look) of a possible trade,
  and also before a review of an open one. At 0.6, an answer of 62% passes and 55% does not.
- **Fees:** the commission ($1 for each stock order) and the trading fee (0.1% of each Bitcoin
  order: $10 on $10,000).
- **Interest and borrow fees:** what a loan costs, and what holding a short (a bet on a fall, made by
  selling borrowed units) costs, each night. Cents here.
- **Daily loss limit:** once the account is down 5% in a day ($500 of $10,000), it opens no trade for
  the rest of that day.
- **Slippage:** getting a slightly worse price than the one seen, 0.05% of each order. Buying $10,000
  of Bitcoin costs about $10 in fee and $5 in slippage; selling it costs about as much again.
- **Stop price:** where code closes a trade to cap its loss: $8,000 of a stock bought at $100 with a
  stop price of $98.75 loses about $100 there.

## The year that went broke (sim 837, 2026-11-30)

10 March 2024 to 9 March 2025, with the old settings (bets of 20 to 200%, cut-off 0.5). Real money:
$3.17; 59 minutes. Holding the five assets over the same days (sim 838) ended at $12,121.50.

| When | Account |
|---|---|
| 10 March 2024 | $10,000 |
| Last day above $5,000 | late April 2024 |
| Last day above $1,000 | late July 2024 |
| Last day above $100 | mid-October 2024 |
| 2 December 2024 (step 58527) | below zero: -$0.52, -$1.52 a step later, -$1.54 at the sim's end |

| Where the $10,001.54 went | Dollars |
|---|---|
| Fees | $6,204 |
| Slippage | $3,641 |
| Loan interest and borrow fees | $13 |
| The trades themselves, before those costs | $143 |

It opened 1,616 trades, 1,152 of them in Bitcoin, and Bitcoin took $7,914 of the fees and slippage.
Its trades roughly broke even; trading about six times a day, with up to twice the account, did the
rest. From 2 December the agent sat idle: nothing stopped a sim whose account was at zero, which
[#310](https://github.com/lofeodo/agentic-jev-trader/pull/310) fixed.

## The trials (sims 839, 841, 842, 2026-12-01)

The same 30 days, 10 March to 8 April 2024 (steps 32833 to 35712), run in parallel as free sims on
commit 0bf6610. Real money: $1.00 ($0.33 for A, $0.28 for B, $0.38 for C). No failed calls, no
duplicate records. The "old" column is sim 837's own first 30 days.

| | Old | A | B | C | Holding the five assets |
|---|---|---|---|---|---|
| Bet sizes (% of the account) | 20, 40, 80, 120, 200 | 10, 20, 40, 60, 100 | 20, 40, 80, 120, 200 | 5, 10, 20, 30, 50 | - |
| Most held at once, in one position and in all | 200% | 100% | 200% | 50% | - |
| Cut-off | 0.5 | 0.6 | 0.75 | 0.5 | - |
| Sim | 837 | 839 | 841 | 842 | 840 |
| **Ended at** | **$6,556** | **$9,028** | **$9,599** | **$8,844** | **$10,421** |
| Fees, slippage, interest | $3,462 | $1,190 | $172 | $1,168 | $22 |
| The trades before those costs | +$18 | +$218 | -$228 | +$13 | +$443 |
| Trades opened | 173 | 86 | 7 | 169 | 5 |
| of them Bitcoin | 120 | 56 | 4 | 116 | 1 |
| Average bet, Bitcoin | $8,333 | $5,879 | $11,241 | $2,759 | $1,998 |
| Trades that made money after fees | 33 of 172 | 20 of 86 | 1 of 7 | 29 of 169 | - |
| Average win | $100 | $80 | $13 | $40 | - |
| Average loss | $48 | $39 | $69 | $17 | - |
| Average time held, in 15-minute steps | 15 | 27 | 49 | 18 | - |
| Closed by Jev / at the stop price / at the sim's end | 90 / 82 / 0 | 42 / 43 / 1 | 0 / 6 / 1 | 97 / 70 / 2 | - |
| Screens (the quick question before a full evaluation): yes | 187 of 3,199 | 86 of 3,910 | 7 of 4,668 | 196 of 3,404 | - |
| Days the 5% daily loss limit was reached | 4 | 0 | 0 | 0 | - |

Wins, losses and times held are of closed trades; the old settings' one trade still open on day 30
is left out of them.

### How each behaved

- **A, half bets and 0.6:** half as many trades, held nearly twice as long. The only one with a real
  profit before costs.
- **B, the old bets and 0.75:** barely traded: 7 trades, all bets on a rise. Jev closed none itself,
  since the cut-off also silences the reviews of open trades. It lost least because it did least, and
  it would leave too few records to remember.
- **C, quarter bets and 0.5:** traded as often as before, only smaller.

### What the figures say

- No setting covers its costs. With A, C and the old settings a win is about twice the size of a
  loss, so about 1 trade in 3 must win for the account to end where it started; about 1 in 5 does.
- If every month went like this one, $10,000 would be about $4,400 after 8 months with A, $3,700
  with C, $7,200 with B, and $340 with the old settings. Rough.
- One month and one sim each. Jev does not answer exactly the same way twice, so small differences
  between columns mean little.
- Not tried: quarter bets with 0.6 (a guess: about $9,500 after the month).

## The second build-up, in two sims (843 and 845, 2026-12-01 and 02)

The developer's plan on 2026-12-01 (ADR 0020): two build-up sims in date order, with settings A,
leaving the test days (10 March to 8 May 2025) alone. Each starts from a pretend $10,000. Both
finished, with no duplicate records and no failed replies. Sim 845's memory, which holds both sims'
records (about 20 months), is the base memory.

| | Sim 843 | Sim 845 |
|---|---|---|
| Days | 3 July 2023 to 9 March 2024 (251) | 10 March 2024 to 9 March 2025 (365) |
| Memory | none (Jev alone) | a copy of sim 843's, growing as it went; Claude Haiku picks past decisions for Jev |
| **Ended at** | **$2,359** | **$8,073** |
| Holding the five assets over the same days | $13,226 (sim 844) | $12,122 (sim 838) |
| Fees and slippage | $6,980 | $2,291 |
| The trades before those costs | -$655 | +$365 |
| Full evaluations / trades opened | 917 / 894 | 2,558 / 267 |
| of the trades, Bitcoin | 583 | 27 |
| Trades that made money after fees | 175 of 894 (20%) | 85 of 267 (32%) |
| Average win / loss after fees | $25 / -$17 | $29 / -$24 |
| Closed by Jev / at the stop price | 426 / 467 | 174 / 93 |
| Real money | $2.95 (Jev) | $6.60 ($4.27 Jev, $2.32 Claude Haiku) |
| Time | 59 minutes, in two parts | 4 hours 22 minutes |

How each ended, at the end of each 30-day stretch:

| Stretch | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | end |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Sim 843 | $8,722 | $7,604 | $6,482 | $4,971 | $4,216 | $3,725 | $3,177 | $2,671 | $2,359 | | | | |
| Sim 845 | $9,848 | $9,470 | $9,403 | $9,448 | $9,100 | $9,129 | $8,844 | $8,816 | $8,586 | $8,579 | $8,357 | $8,337 | $8,073 |

- Sim 843 stopped once, on day 63, when the Jev account ran out of credits, and was resumed from its
  last save after they were added.
- With memory the agent looked closely at about as many trades, but turned 2,291 of 2,558 down,
  Bitcoin above all: past Bitcoin trades had mostly lost. So it paid a third of the fees.
- This is no test of memory. The two sims cover different days and nothing ran beside sim 845
  without memory. The measurement sims make that comparison.
- The benchmark's 50 moments draw from sim 845. Bitcoin had no position review in its last 30 days,
  so its 5 come from as far back as December 2024.

The dataset's other free days are 9 May 2025 to 31 October 2026 (541 days). Records made there come
after the test days, so they cannot be the memory a test starts from.
