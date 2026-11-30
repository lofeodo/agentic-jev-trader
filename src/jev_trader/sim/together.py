"""Asking about a step's assets at the same time (spec appendix 11, section 5).

`ask_together` runs one task per asset, each in a thread of its own, and returns once all have
ended. A task makes its own asset's calls in order; which calls may go together is the caller's
to know (`jev_trader.sim.agent`).

When a task fails, the others make no further call: they ask `Others.check` before each one,
which then raises. Calls already under way are waited for, so none is left running when the
sim stops. The error raised is the first failed task's in the order given (so, in the agent's
steps, the first asset's), as when the tasks ran one after another.
"""

import contextvars
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, wait


class AnotherFailed(Exception):
    """Another task failed, so this one stops. Never raised out of `ask_together`."""


class Others:
    """What one task knows of the tasks running beside it."""

    def __init__(self):
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def check(self) -> None:
        """Before each call: raises once another task has failed."""
        if self._stop.is_set():
            raise AnotherFailed


def ask_together(tasks: Sequence[Callable[[Others], None]]) -> None:
    """Run every task, at the same time when there are several."""
    others = Others()
    if len(tasks) == 1:
        tasks[0](others)
        return
    if not tasks:
        return

    def run(task: Callable[[Others], None]) -> None:
        try:
            task(others)
        except BaseException:
            others.stop()
            raise

    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        # Each thread gets a copy of the caller's context, where LangSmith keeps whether tracing
        # is on and which trace is open.
        asked = [
            pool.submit(contextvars.copy_context().run, run, task) for task in tasks
        ]
        try:
            wait(asked)
        except BaseException:  # stopped by hand
            others.stop()
            raise
    errors = [error for one in asked if (error := one.exception()) is not None]
    for error in errors:
        if not isinstance(error, AnotherFailed):
            raise error
