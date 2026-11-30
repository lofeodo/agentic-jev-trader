"""Asking about a step's assets at the same time (spec appendix 11, section 5).

`ask_together` runs one task per asset, each in a thread of its own, and returns once all have
ended. A task makes its own asset's calls in order; which calls may go together is the caller's
to know (`jev_trader.sim.agent`).

When a task fails, or the sim is stopped by hand, the others stop before their next call: they
ask `StopSignal.check`, which then raises. Calls already under way are waited for, so none is
left running when the sim stops.

Choices the spec leaves to the build:

- The error raised is the first failed task's in the order given (so, in the agent's steps, the
  first asset's), as when the tasks ran one after another.
"""

import contextvars
import functools
import threading
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, wait

# Python on Windows notices Ctrl-C only between waits, so a wait is never longer than this.
_WAIT_SECONDS = 0.2


class AnotherFailed(Exception):
    """Another task failed, so this one stops. Never raised out of `ask_together`."""


class StopSignal:
    """Tells the tasks running side by side that one of them failed."""

    def __init__(self):
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def check(self) -> None:
        """Before each call: raises once another task has failed."""
        if self._stop.is_set():
            raise AnotherFailed

    def checked[T](self, service: T) -> T:
        """`service` with the signal checked before every call to one of its methods."""
        return _Checked(service, self)  # type: ignore[return-value]


class _Checked:
    def __init__(self, service: object, stop_signal: StopSignal):
        self._service, self._stop_signal = service, stop_signal

    def __getattr__(self, name: str):
        value = getattr(self._service, name)
        if not callable(value):
            return value

        @functools.wraps(value)
        def after_check(*args, **kwargs):
            self._stop_signal.check()
            return value(*args, **kwargs)

        return after_check


def ask_together(tasks: Sequence[Callable[[StopSignal], None]]) -> None:
    """Run every task, at the same time when there are several."""
    stop_signal = StopSignal()
    if len(tasks) == 1:
        tasks[0](stop_signal)
        return
    if not tasks:
        return

    def run(task: Callable[[StopSignal], None]) -> None:
        try:
            task(stop_signal)
        except BaseException:
            stop_signal.stop()
            raise

    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        # Each thread gets a copy of the caller's context, where LangSmith keeps whether tracing
        # is on and which trace is open.
        asked = [
            pool.submit(contextvars.copy_context().run, run, task) for task in tasks
        ]
        try:
            while wait(asked, _WAIT_SECONDS).not_done:
                pass
        except BaseException:  # stopped by hand
            stop_signal.stop()
            raise
    errors = [error for one in asked if (error := one.exception()) is not None]
    for error in errors:
        if not isinstance(error, AnotherFailed):
            raise error
