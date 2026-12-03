# RDS moves up to db.t4g.small

Supersedes ADR 0018's size ("RDS runs at its smallest size") and its cost line. The rest of ADR 0018 stands.

During the measurement sims ([#125](https://github.com/lofeodo/agentic-jev-trader/issues/125), 2026-12-02 and 03), the smallest size, `db.t4g.micro`, ran out of working memory (RAM, the computer's short-term memory, not the agent's memory of past episodes). It has 1 GB. With three or four sims running at once, plus the memory server's searches, AWS reported it had under about 110 MB free most of the time. Then it logged "a database workload is causing the system to run critically low on memory", restarted Postgres, and halved Postgres's cache by itself. Every connection died at each such restart, and the sims, the memory server and the API froze on their dead connections. So RDS moves up one size, to `db.t4g.small`: 2 GB, same region, same disk. The last 9 sims of #125 ran on it without a freeze.

## Considered options

- **Stay on the micro and run fewer sims at once**: free, but about twice the hours, and the first freeze came with only three sims running. Rejected.
- **A size larger than small**: not needed for four sims at once. Rejected for cost.

## Consequences

- **Cost.** About 3.5 cents an hour for the database while it is on, instead of 1.8. With its internet address (0.5 cents), about 4 cents an hour, or about $26 a month if left on. The disk ($2.50 a month) is unchanged. A database left on now reaches the $5 budget alarm in about 5 days instead of about 9.
- **Going back.** Moving back to the micro is the same one-line change in `infra/terraform/rds/main.tf` and an `apply`. That would make sense only if no more than one or two sims run at once.
- **Still open.** The programs set no time limit on a database connection, so the next time a connection dies they will freeze again rather than fail. That is separate from the size.
