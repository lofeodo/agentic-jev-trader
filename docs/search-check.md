# The free check of the episode search's values (sim 845, 2026-12-02)

Before the agent bets, it reads a few past decisions picked because they looked like the present
moment. If the search that picks them works, a past bet on Bitcoin that ended up losing $40 on a
morning like this one warns it off a similar bet now. If it doesn't, the agent reads past
decisions no more alike than random ones, and memory can't help the account. This check, ticket
[#123](https://github.com/lofeodo/agentic-jev-trader/issues/123) (spec appendix 9, section 7), asks
whether the search picks better than random, and settles its two hand-set values.

**Frozen on 2026-12-02: shape share 50%, bar decay 15%, the starting values.** Every later sim
(the LLM benchmark and the measurement sims) searches with them
(`src/jev_trader/memory/search.py`).

## Words used

- **Episode:** the stored record of one decision: what the market looked like, what was decided,
  and how it turned out.
- **Episode search:** finding the past episodes most like the present moment. It ranks them two
  ways: by the feature vector and by the situation text (the paragraph describing the moment). It
  merges the two rankings and keeps the top 10.
- **Bar:** one 15-minute slice of an asset's prices: where it opened, its highest and lowest, and
  where it closed. A stock at $100 that touched $101 and $99.50 and closed at $100.40 is one bar.
- **Feature vector:** the moment written as 58 numbers: the shapes of the last 8 bars and 10
  context measurements (the asset's surroundings, such as its short-term and long-term trend and
  its volume against normal). Two moments whose numbers are close look alike.
- **Shape share:** how much of the feature vector's say the 8 bars' shapes get, the context
  getting the rest. At 50% each half counts the same.
- **Bar decay:** how much less each older bar counts than the one after it. At 15%, of the shapes'
  half of the say, the newest bar holds about a fifth (20.6%) and the oldest about a sixteenth
  (6.6%).
- **Went the same way:** the price moved in the same direction (up, down or flat) over the same
  time after each decision. A stock that rose from $100.00 to $100.30 in the hour after one
  decision went the same way as Bitcoin rising from $60,000 to $60,050 after another.
- **Random:** every episode the search could have returned, averaged. A coin-toss baseline: about
  half go the same way by luck.
- **Percentage points:** the plain gap between two percentages. 51.5% against 50.0% is 1.5
  points, not 1.5%.

## The memory checked

Sim 845's memory, the base memory: both build-up sims' episodes, 3 July 2023 to 9 March 2025
(`docs/build-up-settings.md`). 4,629 of its 4,664 episodes were checked: an episode needs at least
10 earlier ones to look anything up. The check calls no model. Its one cost was the database being
on for under an hour, about 2 cents.

## Price read 4 bars (one hour) after the decision, every pair of values

Of each episode's 10 most similar, the share that went the same way as it did. "Feature vector
alone" ranks by the 58 numbers only, without the situation text: it is the only part these two
values change.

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

## The starting values at the other two read times

| Price read | The 10 most similar went the same way | Feature vector alone | Random |
|---|---|---|---|
| 1 bar (15 minutes) after | 50.7% | 50.3% | 49.9% |
| 4 bars (one hour) after | 51.5% | 51.1% | 50.0% |
| At the end of the decision's day | 50.3% | 50.4% | 49.9% |

## What it says

- **The search passes the spec's test, but clearly only at one hour.** There, similar past
  episodes went the same way as the one being looked up 51.5% of the time, against 50.0% for
  random ones. At 15 minutes (0.8 points ahead) and at the end of the day (0.4 points ahead), the
  lead is too small to tell from luck. The agent's trades last about an hour or more, so the
  one-hour reading matters most.
- **The lead is small.** Out of 100 similar episodes, about 1 or 2 more moved the same way than out
  of 100 random ones. Prices 15 minutes to a day ahead are close to a coin toss, so a small lead
  is what was expected. Part of it may come from timing rather than from the values: episodes
  close in time can move together whatever they looked like (two coins falling on the same
  morning). No statistical test was run on these figures.
- **The two values hardly matter.** All nine pairs land within 0.3 points of each other (51.3% to
  51.6%). Over about 4,600 episodes, a gap that small could easily come from luck, as a fair coin
  tossed 4,600 times rarely lands on exactly 50% heads. 30% / 15% came out best by 0.1 point. That is no
  reason to leave the starting values, so they stay ("reliability first").

## How to run it again

The check is free, but it needs the database on, which costs about 2.3 cents an hour: ask first,
and stop it after.

```
conda run -n agentic-jev-trader python infra/rds.py start
conda run -n agentic-jev-trader python -m jev_trader.memory check-search --sim 845 --shape-share 0.5 0.3 0.7 --bar-decay 0.15 0.1 0.2
conda run -n agentic-jev-trader python -m jev_trader.memory check-search --sim 845 --after 1_bar
conda run -n agentic-jev-trader python -m jev_trader.memory check-search --sim 845 --after end_of_day
conda run -n agentic-jev-trader python infra/rds.py stop
```
