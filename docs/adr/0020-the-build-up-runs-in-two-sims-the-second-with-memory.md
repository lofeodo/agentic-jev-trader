# The build-up runs in two sims, the second with memory

Supersedes, in ADR 0007: that the build-up is one year-long sim, that the base memory is built by a sim that reads no memory, and that no memory collects records from one sim to the next. With it go the spec's sentences on the build-up (appendix 9, section 5; appendix 8, section 3), ADR 0010's "in which Jev trades alone" and ADR 0007's consequences about records of an agent without memory, for the second sim. ADR 0007's date rule stands: a sim starts only from a memory whose records all come before its own first step, so the agent never remembers its own future.

A memory is the records a sim leaves behind: each decision it made and how it turned out ("bet $800 on a rise; closed 6 bars later, up $9"). The base memory is the one every sim that counts starts from a copy of. The first build-up sim (837) lost its whole pretend account to fees, and the settings changed (ADR 0019), so the build-up is run again. Decided by the developer on 2026-12-01, in date order:

1. 3 July 2023 to 9 March 2024, Jev (the decision model) alone.
2. 10 March 2024 to 9 March 2025, with memory, starting from a copy of the first one's memory. The LLM (the language model that picks which past decisions Jev reads) takes part.

Each starts from a fresh $10,000. The second one's memory holds both sims' records, so once it finishes it is the base memory: about 20 months of records, all before the test days (10 March to 8 May 2025). Until it finishes, or if it stops for any reason, the first one's 8 months are the base memory, with no warning on a sim that starts from them.

ADR 0007 refused this for cost: a year with the LLM was put at about $30. Measured since: an LLM pick costs about $0.0006 a decision in one day's sim, where $0.0022 was assumed, and the new settings make fewer decisions.

## Considered Options

- **Replay the year before, with sim 837's memory.** Sim 837's records come after it: the agent would remember its own future. The dataset also has only 8 tradable months before March 2024.
- **Run the year after the test days (from 9 May 2025) with memory.** Its records come after the test days, so the test would have to move to new days and a new dataset.
- **One sim of 20 months with memory from an empty start.** One account for all of it, and its first weeks have nothing to look up.
- **Redo the one year without memory.** Nearer ADR 0007, with 12 months of records instead of 20.

## Consequences

- The second sim's decisions were made while reading memory and an LLM's picks, so the base memory is tilted toward the LLM that ran it, the default one, when both LLMs are later compared.
- Neither sim is a test of memory: nothing runs beside the second without it. The measurement sims are.
- A build-up sim with memory saves every sim day, as other sims with memory do, not every 14.
- The benchmark draws its moments from the second sim's own decisions, its last 30 days first, reaching further back for an asset with fewer than 5 of a kind there, as the spec says.
- The New trading sim form still starts build-up sims without memory. One with memory is started through the API.
