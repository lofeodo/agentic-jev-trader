# Results: the 18 measurement sims

Does the trading agent end with more money when it can look up its own past decisions and how they turned out ("memory", each record an *episode*) than when it cannot? This page holds the answer for version 1 (spec appendix 9, section 6; appendix 10, section 15), read from the app on 2026-12-03, after the sims finished. How the measurement sims went, and what went wrong on the way, is in [#125](https://github.com/lofeodo/agentic-jev-trader/issues/125).

**In short:** with $10,000 of made-up money, the agent with memory ended with more than the agent without in all four comparisons: two test periods (a falling market and a rising one) times two LLMs (the language models that pick which episodes Jev sees). But in the rising market every agent lost money, while simply holding the five assets it trades gained $1,775. With memory the agent lost less, and it traded far less, which looks like the main reason. It did not make money there.

## How it was measured

Every sim replays 30 real days of prices, 15 minutes at a time, starting with $10,000 of made-up money. It trades five assets: SPY (a fund that holds the 500 largest US companies, the S&P 500, so $100 in it is $100 spread over all of them), Apple, JPMorgan Chase, Exxon Mobil and Bitcoin.

- **Two test periods**, never added together. The falling market runs from 10 March to 8 April 2025. The rising market runs from 9 April to 8 May 2025.
- **Three repeats** of each market. Jev (the model that decides the trades) answers the same question a little differently each time, so the same days end differently. Repeating them shows how much of a result is that wobble.
- **Three sims side by side** in each repeat: with memory using Claude Haiku as the LLM that picks which episodes to show Jev, with memory using GLM Flash, and without memory (Jev alone).
- **The memory they start from**, the *base memory*, is the episodes left by two *build-up sims*: sims that only fill memory, run over the days before the test periods (sim 843, July 2023 to March 2024, then sim 845, March 2024 to March 2025). That makes 2 markets x 3 repeats x 3 sims = 18 sims.
- **Holding the five assets** is shown beside every sim. That means buying all five on day one with the $10,000, in equal shares, and doing nothing else. It is the bar a trader has to beat.

**How a verdict is read.** Take the average ending account of the 3 sims with memory, minus the average of the 3 without. Compare that gap with how far repeats typically land from their own average, the *standard deviation*, with the two groups' figures combined into one (*pooled*). Example: $10,400 against $10,150 is a $250 gap. If the repeats typically land $79 apart, the gap is bigger than the wobble: memory **helped**. A gap that far the other way means memory **hurt**. Anything in between means we **can't tell**.

**The two winners per market.** The *performance winner* is the LLM whose sims with memory ended higher, by the same test. The *price winner* is the LLM that cost fewer real dollars per full evaluation or position review, its thinking included, with no margin either way. A full evaluation is the agent's deciding look at a possible trade; a position review is its look at a trade it already holds.

## Verdicts and winners

![The Comparison screen: verdicts and winners per market](screenshots/results/comparison.png)

The Comparison screen. In the rising market's chart the two end labels overlap; they read Claude Haiku +$1,300 and GLM Flash +$1,438.

### Falling market, 10 March to 8 April 2025

Holding the five assets: $10,000 became $8,779 (-$1,221).

| | Repeat 1 | Repeat 2 | Repeat 3 | Average |
|---|---|---|---|---|
| Without memory | $9,830 | $9,455 | $9,869 | $9,718 |
| With memory, Claude Haiku | $9,932 | $9,833 | $10,051 | $9,939 |
| With memory, GLM Flash | $9,916 | $10,324 | $10,083 | $10,108 |

- **Claude Haiku: memory helped.** $221 higher on average; the repeats typically land $179 apart.
- **GLM Flash: memory helped.** $389 higher on average; the repeats typically land $217 apart.
- **Performance winner: GLM Flash**, narrowly: $169 above Claude Haiku, against a $164 spread.
- **Price winner: Claude Haiku**, $0.0025 per full evaluation or position review, against $0.0027 for GLM Flash. These are real dollars, Jev and the LLM together.
- Seconds per full evaluation: Claude Haiku 2.8, GLM Flash 5.8. Lookups used per full evaluation (spec appendix 9, section 6) are not recorded yet; the app says so.

### Rising market, 9 April to 8 May 2025

Holding the five assets: $10,000 became $11,775 (+$1,775).

| | Repeat 1 | Repeat 2 | Repeat 3 | Average |
|---|---|---|---|---|
| Without memory | $7,898 | $8,441 | $8,196 | $8,178 |
| With memory, Claude Haiku | $9,448 | $9,607 | $9,380 | $9,478 |
| With memory, GLM Flash | $9,689 | $9,425 | $9,735 | $9,617 |

- **Claude Haiku: memory helped.** $1,300 higher on average; the repeats typically land $209 apart.
- **GLM Flash: memory helped.** $1,438 higher on average; the repeats typically land $226 apart.
- **Performance winner: none.** GLM Flash ended $138 above Claude Haiku, inside the $144 spread.
- **Price winner: Claude Haiku**, $0.0025 against $0.0027.
- Seconds per full evaluation: Claude Haiku 2.7, GLM Flash 4.8. Lookups used: not recorded yet.

## Each sim's key figures

What the columns mean, with a $10,000 example:

- **Ending account**: the account value at the sim's last step, open trades counted at their price then.
- **Against holding**: the ending account minus what holding the five assets ended with. $9,932 against holding's $8,779 is +$1,153.
- **Won**: the share of trades that made money. 4 winners out of 10 trades is 40%.
- **Gains / losses**: all money won on winning trades divided by all money lost on losing ones (the *profit factor*). $930 won against $1,000 lost is 0.93; above 1 means the trades made money overall.
- **Biggest drop**: the largest fall from a high point to a later low (the *maximum drawdown*). An account that reached $10,100 and later sank to $9,400 shows -$700.
- **Daily swing**: how much the account typically moved in a day, up or down (the standard deviation of its daily change). Days of +$150, -$150, +$150 and -$150 swing about $150.
- **Sharpe**: how much the account gained for each unit of swing, scaled to a year (the *Sharpe ratio*). An account that gains a steady $10 a day with a $50 daily swing scores well (about 3.8); one that gains the same $10 but swings $500 scores poorly (about 0.4). Above 1 is good; a sim that lost money scores below 0.
- **Real $ spent**: what Jev and the LLM cost in real dollars, not made-up ones. $0.53 is 53 real cents.

### Falling market

| Sim | Who | Repeat | Ending account | Profit | Against holding | Trades | Won | Gains / losses | Biggest drop | Daily swing | Sharpe | Real $ spent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 848 | With memory / Claude Haiku | 1 | $9,932 | -$68 | +$1,153 | 39 | 41% | 0.93 | -$676 | $145 | -0.15 | $0.53 |
| 849 | With memory / GLM Flash | 1 | $9,916 | -$84 | +$1,137 | 43 | 37% | 0.92 | -$748 | $151 | -0.20 | $0.58 |
| 850 | Without memory | 1 | $9,830 | -$170 | +$1,051 | 94 | 31% | 0.93 | -$741 | $138 | -0.66 | $0.35 |
| 851 | With memory / Claude Haiku | 2 | $9,833 | -$167 | +$1,054 | 43 | 35% | 0.86 | -$779 | $150 | -0.54 | $0.53 |
| 852 | With memory / GLM Flash | 2 | $10,324 | +$324 | +$1,545 | 40 | 38% | 1.38 | -$537 | $140 | 1.54 | $0.56 |
| 853 | Without memory | 2 | $9,455 | -$545 | +$676 | 92 | 28% | 0.80 | -$1,246 | $126 | -2.67 | $0.35 |
| 854 | With memory / Claude Haiku | 3 | $10,051 | +$51 | +$1,272 | 41 | 44% | 1.05 | -$706 | $154 | 0.35 | $0.53 |
| 855 | With memory / GLM Flash | 3 | $10,083 | +$83 | +$1,304 | 41 | 39% | 1.08 | -$838 | $143 | 0.51 | $0.58 |
| 856 | Without memory | 3 | $9,869 | -$131 | +$1,090 | 91 | 30% | 0.94 | -$904 | $146 | -0.42 | $0.35 |

Holding the five assets: $8,779, a biggest drop of -$1,794, a daily swing of $168, Sharpe -4.68.

### Rising market

| Sim | Who | Repeat | Ending account | Profit | Against holding | Trades | Won | Gains / losses | Biggest drop | Daily swing | Sharpe | Real $ spent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 857 | With memory / Claude Haiku | 1 | $9,448 | -$552 | -$2,327 | 20 | 20% | 0.30 | -$552 | $63 | -5.68 | $0.51 |
| 858 | With memory / GLM Flash | 1 | $9,689 | -$311 | -$2,086 | 19 | 32% | 0.45 | -$311 | $59 | -3.32 | $0.57 |
| 859 | Without memory | 1 | $7,898 | -$2,102 | -$3,877 | 100 | 21% | 0.33 | -$2,369 | $144 | -9.26 | $0.33 |
| 861 | With memory / Claude Haiku | 2 | $9,607 | -$393 | -$2,168 | 24 | 29% | 0.50 | -$398 | $78 | -3.19 | $0.53 |
| 862 | With memory / GLM Flash | 2 | $9,425 | -$575 | -$2,350 | 23 | 26% | 0.32 | -$669 | $48 | -7.68 | $0.57 |
| 863 | Without memory | 2 | $8,441 | -$1,559 | -$3,334 | 93 | 26% | 0.45 | -$1,851 | $116 | -8.26 | $0.34 |
| 864 | With memory / Claude Haiku | 3 | $9,380 | -$620 | -$2,396 | 22 | 18% | 0.33 | -$620 | $61 | -6.53 | $0.52 |
| 865 | With memory / GLM Flash | 3 | $9,735 | -$265 | -$2,040 | 24 | 38% | 0.61 | -$336 | $34 | -4.97 | $0.55 |
| 866 | Without memory | 3 | $8,196 | -$1,804 | -$3,580 | 99 | 22% | 0.44 | -$2,051 | $137 | -8.29 | $0.33 |

Holding the five assets: $11,775, a biggest drop of -$695, a daily swing of $232, Sharpe 4.85.

Sim 860 is missing from the list: it is the sim holding the five assets over the rising market, which the app draws as the bar beside each sim.

## What kind of trader memory made

These figures describe; only the verdicts above decide. Averages over each group's three sims, from each sim's Measurements on its page:

| | Trades per sim | Share of trades betting on a rise | Average hours held |
|---|---|---|---|
| Falling, without memory | 92 | 47% | 6.4 |
| Falling, with memory (Haiku / GLM) | 41 / 41 | 2% / 4% | 1.3 / 1.6 |
| Rising, without memory | 97 | 70% | 2.9 |
| Rising, with memory (Haiku / GLM) | 22 / 22 | 0% / 0% | 0.8 / 1.0 |

- **With memory, the agent almost only bet on prices falling**, in both markets. Such a bet is a *short* trade: a $1,000 short on Apple gains $50 if Apple falls 5%, and loses $50 if it rises 5%. Without memory it bet both ways. Betting on falls suits the falling market. In the rising market it went against the trend, and it won only 18% to 38% of its trades.
- **With memory, it traded far less**: about a quarter as many trades in the rising market, and it held each for about an hour. Its trades there were no better (about as many won, and the loss per trade was a little larger), so trading less looks like the main reason it lost less. This is read off the figures, not tested.
- A likely cause, not checked: the episodes in the base memory may lean towards bets on a fall, and memory shows Jev those. Worth a look before any change to memory.

## Limits

- **The same days, replayed.** The repeats show how much Jev's answers wobble on these 60 days. They do not show whether memory would help on other days; the two markets are the only guard.
- **Luck.** If memory did nothing at all, each comparison would still read "helped" about 1 time in 7 by luck. Four out of four is more than luck tends to give, but the four are not fully separate: in each market both LLMs are compared with the same three sims without memory, so one unlucky group without memory would make both verdicts read "helped". The two markets are the stronger sign: memory helped in both.
- **Real costs are not subtracted.** The models' real dollars are shown beside each result, not taken out of the made-up $10,000.
- **The default LLM stays `claude-haiku-5-5`** until the developer changes it. GLM Flash did slightly better (clearly so only in the falling market). Claude Haiku is slightly cheaper and about twice as fast.

## What it cost

Real dollars on the models, from the app's spending records: $1.59 for the three Claude Haiku sims in the falling market and $1.57 in the rising one; $1.73 and $1.69 for GLM Flash; $1.04 and $1.00 for the sims without memory (Jev alone). That is $8.62 for the 18 sims, plus $0.13 for a one-week free sim with memory run first as a check (sim 846, 9 to 15 May 2025), against the spec's estimate of about $34 to $39. The database on AWS RDS is billed apart, by the hour.

## The app

The list of sims, each against holding the five assets:

![The list of sims, measurement sims first](screenshots/results/sims-list.png)

The best sim, 852 (falling market, with memory, GLM Flash, repeat 2): its account (solid) against holding (dashed) and the other two sims of its repeat (faint). "Replaying 9 Apr 2025, 00:00 UTC" is the moment its last step ended, midnight at the close of 8 April:

![Sim 852's page: account value against holding the five assets](screenshots/results/sim-852.png)

## Where the data is

Every table was saved on the developer's computer after the sims, as one file in `saved-tables/` (gitignored), with:

```
conda run -n agentic-jev-trader python -m jev_trader.storage save
```

Loading that file into any Postgres with the logins, the database and pgvector brings the app back:

```
conda run -n agentic-jev-trader python -m jev_trader.storage restore saved-tables/trading_agent-20261203-164544.dump
```
