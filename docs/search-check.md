# The free check of memory's search values (sim 845, 2026-12-02)

When the agent looks up past moments like the present one, the search ranks them partly by two
values set by hand (spec appendix 9, section 7; `src/jev_trader/memory/search.py`):

- **Shape share:** how much of the say the shapes of the last 8 bars (15-minute price candles) get
  against their surroundings (the context: the trend, the time of day, and so on). 50% is half each.
- **Bar decay:** how much less each older bar counts than the one after it. At 15%, the newest bar
  counts 10.3% of the say and the oldest 3.3%.

The check asks: for each past decision in memory, did the 10 decisions the search calls most
similar see the price go the same way (up, down or flat) more often than decisions picked at
random? If the search finds nothing useful, similar and random come out the same. It calls no
model and cost nothing but under an hour of the database being on (about 2 cents).

**Frozen on 2026-12-02: shape share 50%, bar decay 15%, the starting values.** Every later sim
(the LLM benchmark and the measurement sims) searches with them.

## The memory checked

Sim 845's memory, the base memory: both build-up sims' records, 3 July 2023 to 9 March 2025
(`docs/build-up-settings.md`). 4,629 of its 4,664 records were checked; a record needs at least 10
records before it to look anything up.

## Price read 4 bars (one hour) after the decision, every pair of values

| Shape share | Bar decay | The 10 most similar went the same way | Feature vector alone | Random |
|---|---|---|---|---|
| **50%** | **15%** | **51.5%** | **51.1%** | **50.0%** |
| 50% | 10% | 51.5% | 51.0% | 50.0% |
| 50% | 20% | 51.5% | 51.1% | 50.0% |
| 30% | 15% | 51.6% | 51.0% | 50.0% |
| 30% | 10% | 51.5% | 50.9% | 50.0% |
| 30% | 20% | 51.5% | 51.1% | 50.0% |
| 70% | 15% | 51.5% | 51.0% | 50.0% |
| 70% | 10% | 51.3% | 51.0% | 50.0% |
| 70% | 20% | 51.5% | 51.1% | 50.0% |

"Feature vector alone" is the search's number-based ranking without its text half: the only part
these two values change.

## The starting values at the other two read times

| Price read | The 10 most similar went the same way | Random |
|---|---|---|
| 1 bar (15 minutes) after | 50.7% | 49.9% |
| 4 bars (one hour) after | 51.5% | 50.0% |
| At the end of the decision's day | 50.3% | 49.9% |

## What it says

- **The search passes the spec's test.** Similar past decisions went the same way more often than
  random ones at all three read times. Most clearly one hour on: 51.5% against 50.0%.
- **The lead is small.** Out of 100 lookups, the 10 similar records point the right way in about 1
  or 2 more cases than random records would. Prices 15 minutes to a day ahead are close to a coin
  toss, so a small lead is what was expected. Part of it may come from timing rather than from the
  values: decisions close in time can move together whatever they looked like.
- **The two values hardly matter.** All nine pairs land within 0.3 points of each other (51.3% to
  51.6%). With about 4,600 records, a gap that small is chance. 30% / 15% came out best by 0.1
  point. That is no reason to leave the starting values, so they stay ("reliability first").

## How to run it again

Free; it needs the database on (`infra/rds.py start`, then `stop`):

```
conda run -n agentic-jev-trader python -m jev_trader.memory check-search --sim 845 --shape-share 0.5 0.3 0.7 --bar-decay 0.15 0.1 0.2
conda run -n agentic-jev-trader python -m jev_trader.memory check-search --sim 845 --after 1_bar
conda run -n agentic-jev-trader python -m jev_trader.memory check-search --sim 845 --after end_of_day
```
