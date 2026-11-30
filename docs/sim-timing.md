# Sim timing runs

How long one step of a sim takes (one 15-minute tick of the replay), and where that time goes:
the database, Jev, the LLM, memory's lookups, and the rest (the sim's own work). Spec appendix
11, section 6: two "before" runs on Snowflake, two "after" runs on Postgres (ADR 0018). Each is
one sim day (96 steps) of `sim practice` on the same day of dataset 1, run alone.

The figures are the last line of each run's output, `Timing, average of N steps: ...`, in
seconds per step.

All four runs replay steps 9409 to 9504 of dataset 1; the runs with memory start from a copy of
sim 201's memory (`--first-step 9409`, and `--memory-from 201` for the runs with memory).

| Run | Runs on | Sim | Date | Steps | Step | Database | Jev | LLM | Memory | Rest |
|---|---|---|---|---|---|---|---|---|---|---|
| Before, without memory | Snowflake | 603 | 2026-11-26 | 96 | 4.40 | 4.12 | 0.28 | 0.00 | 0.00 | 0.00 |
| Before, with memory | Snowflake | 701 | 2026-11-26 | 96 | 6.94 | 4.17 | 0.29 | 0.54 | 1.94 | 0.00 |
| After, without memory | Postgres | 768 | 2026-11-30 | 96 | 0.17 | 0.03 | 0.14 | 0.00 | 0.00 | 0.00 |
| After, with memory | Postgres | 801 | 2026-11-30 | 96 | 0.85 | 0.06 | 0.17 | 0.52 | 0.09 | 0.00 |

The command's `Seconds a step` (setup included): 4.46 for sim 603, 7.02 for sim 701, 0.18 for sim
768, 0.86 for sim 801. Cost: $0.017 for sim 603, $0.033 for sim 701, $0.016 for sim 768, $0.034
for sim 801. LangSmith tracing was on for all four (`LANGSMITH_TRACING=true` in `.env`); its time
is in "rest", 0.00 s a step. The memory server reads Snowflake too, so on Snowflake its 1.94 s is
mostly database time on the server's side.

Sim 768's database time is in two steps: 1.14 s at the first (the run's first reads, not broken
down) and 1.50 s at the last, the day's one save; the other 94 steps show 0.00. The spec assumed
about 0.05 s a save; why this one took 1.50 s is not known. It is one run, taken minutes after RDS
was started.

Sim 801's database time is 1.19 s at the first step and 4.46 s over 14 saves (0.05 to 1.19 s
each); the other 81 steps show 0.00. With memory, a sim saves at the end of the sim day and also
as soon as memory may show more (`SaveRule` in `src/jev_trader/sim/runner.py`), hence 14 saves and
not one. Why a save takes as long as 1.19 s is not known either. It, too, is one run, taken
minutes after RDS was started.

**Done** (appendix 11, section 6): the database part is under 0.1 s a step in both "after" runs
(0.03 and 0.06), averaged over the run's 96 steps, and the recorded-answer tests pass unchanged on
`main` (6841c04, 2026-11-30): all 26 expected results, none rewritten by the speed work. One
scenario, `forced_close`, changed on purpose between the "before" and "after" runs: issue #255
(6e6607a) stopped asking about a position code is already closing. The "after" runs make none of
those calls, so their Jev, LLM and memory parts shrink a little for that reason too.

The "after" runs also ask about a step's assets at the same time (appendix 11, section 5), which
the "before" runs did not: time when several calls are under way at once is counted once, shared
between their parts. So Jev, LLM and memory shrink for that reason too; the database part compares
like for like.

What counts toward no step: what a sim reads once before its first step (its bars, its
settings, its copy of memory). The command's own `Seconds a step` line includes it, so it is
written down beside each run too. LangSmith tracing time falls in "rest": run the before and
after runs with the same tracing setting.
