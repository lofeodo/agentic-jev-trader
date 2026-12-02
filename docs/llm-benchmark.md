# LLM benchmark

Each LLM was handed the same saved moments from the build-up sim, three times each, and asked to pick the past episodes worth showing Jev. Nothing was traded and Jev was not asked. This page is written by code from the attempts' figures (`python -m jev_trader.benchmark`, spec appendix 9, section 8).

## Who is left out

An attempt goes wrong in one of three ways: a failed reply (an answer code cannot use, such as a sentence where a tool call was required), the 60-second limit reached, or a call still failing after 3 retries. A model whose attempts go wrong more than 10 times in 100 (both jobs together, out of the attempts made: more than 15 of a full run's 150) sits out the measurement sims.

- **claude-haiku-5-5**: 0 of 150 attempts went wrong, 0%. Kept: not left out.
- **glm-5.3-flash**: 0 of 150 attempts went wrong, 0%. Kept: not left out.

## Selection overlap

How alike two sets of picked episodes are: the episodes in both divided by the episodes in either. A, B, C against B, C, D is 2 of 4, or 50%; two empty sets count as 100%. The standard deviation says how far the pairs typically sit from the average: pairs of 50% and 100% average 75%, each 25 points away, so it is 25%. If a model agrees with itself 70% of the time and with the other model 65%, the two choose about alike. This decides nothing.

- Full evaluation, claude-haiku-5-5 against itself: 76% on average, standard deviation 23%, over 75 pairs.
- Full evaluation, glm-5.3-flash against itself: 73% on average, standard deviation 21%, over 75 pairs.
- Full evaluation, claude-haiku-5-5 against glm-5.3-flash: 60% on average, standard deviation 24%, over 225 pairs.
- Position review, claude-haiku-5-5 against itself: 64% on average, standard deviation 22%, over 75 pairs.
- Position review, glm-5.3-flash against itself: 62% on average, standard deviation 23%, over 75 pairs.
- Position review, claude-haiku-5-5 against glm-5.3-flash: 52% on average, standard deviation 23%, over 225 pairs.

## Cost

What the attempts cost, thinking (the model's private reasoning, billed like written text) and the saving from prompt caching (text the provider has seen before, read at a lower price) included. The price per job is the average attempt: an early guess at what one full evaluation or one position review costs in a sim, before Jev's own price. Example: at $0.0040 a full evaluation, 250 of them cost $1.00.

- **claude-haiku-5-5**: $0.13 in all; $0.0008 per full evaluation, $0.0009 per position review. Tokens (pieces of words) read 1,065,977, of them from the cache 28,975; written 57,764, of them thinking 31,002.
- **glm-5.3-flash**: $0.14 in all; $0.0010 per full evaluation, $0.0008 per position review. Tokens (pieces of words) read 939,622, of them from the cache 127,040; written 22,243, of them thinking 9,438.

## Habits

Per model, over every attempt, both jobs together. A model that often fails to call a tool is a poor fit however cheap it is, but these figures decide nothing.

- **claude-haiku-5-5**
  - Seconds per evaluation, on average: 2.4
  - Lookups per evaluation, on average (the limit is 6): 0.0
  - Evaluations that reached the limit of 6 lookups: 0
  - Replies that were not a usable tool call: 0
  - Evaluations stopped by three such replies: 0
  - Episode IDs named that were never shown: 0
- **glm-5.3-flash**
  - Seconds per evaluation, on average: 4.9
  - Lookups per evaluation, on average (the limit is 6): 0.3
  - Evaluations that reached the limit of 6 lookups: 0
  - Replies that were not a usable tool call: 0
  - Evaluations stopped by three such replies: 0
  - Episode IDs named that were never shown: 0
