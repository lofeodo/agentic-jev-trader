# Database connections have time limits

Settles the point ADR 0021 left open ("The programs set no time limit on a database connection").

During the measurement sims ([#125](https://github.com/lofeodo/agentic-jev-trader/issues/125)) the database restarted several times. Each restart killed every program's one open connection without a sound, and each program waited for an answer forever: sims sat at one step for hours, still "running"; the memory server and the API answered their health page but hung on every real request. Each had to be found and restarted by hand.

So every connection now carries limits ([#318](https://github.com/lofeodo/agentic-jev-trader/issues/318); `src/jev_trader/storage/postgres.py`, Time limits), all of them psycopg's and Postgres's own settings, used as they come:

- **Logging in** gives up after 10 seconds.
- **A line that died without a sound** is noticed by TCP keepalives (small checks the computer sends along a quiet line): after 20 quiet seconds, one every 5 seconds, dead after 4 unanswered. Windows always waits for 10 unanswered, so 70 seconds there. On Linux (the cluster), `tcp_user_timeout` declares the line dead once 60 seconds pass with nothing from the database, so about 60 seconds there.
- **One statement** is stopped by Postgres after 10 minutes, far beyond the slowest real one (about a second), so only a stuck statement meets it.
- **A memory lookup** the sim sends gives up after 120 seconds: longer than the memory server needs to notice its own dead connection (about 80 seconds), so the server's own error usually arrives first.

A connection that drops raises `DatabaseNotAnswering`, naming the database. The next use opens a new connection, so the memory server and the API recover by themselves once the database is back. A sim does not retry: it ends "failed" with the reason and is resumed from its last save, as any failed sim is. If the database is still down when the sim writes "failed", that write fails too: the row stays "running", the app shows it "not responding" once its job has ended, and the reason is in the job's output only. The health pages still do not read the database; they no longer matter, since no real request hangs.

## Considered options

- **Retry a dropped statement inside the sim**: a save is all or nothing, so a retry is safe, but a database that is down for minutes would keep the sim waiting again, and a resume already does the same thing. Rejected.
- **Time limits written in our own code** (a timer around each statement): more to get wrong than the database driver's own settings. Rejected (reliability first).

## Consequences

- A dead connection shows up as an error within about a minute, in the sim's row (`FAILURE_REASON`) or in the server's log, instead of a freeze.
- A statement that really needs more than 10 minutes would now fail. None does today; a new one that does must raise the limit in `postgres.py`.
