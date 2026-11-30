"""When an agent's sim saves (spec appendix 11, section 3; appendix 6, section 6): once a sim day,
at the day's last step, and, with memory, at once when a decision's outcomes become known, or one
more price of a decision whose outcomes already were. A build-up sim's longer wait is not tested.

Scripted sims (`scripted_sims.py`) on the local Postgres. A sim day is 96 steps: steps 97 to 192,
then 193 to 288. That a save is one trip and all or nothing, and that a step's lookups read nothing
twice, are tested in `test_round_trips.py` and `test_sim_store.py`.
"""

import re

import pytest

from jev_trader.jev.client import JevFailed
from jev_trader.llm.clients import LlmFailed
from jev_trader.sim.runner import SaveRule
from tests.postgres.helpers import database, env_through
from tests.postgres.made_up_memory import write
from tests.postgres.scripted_sims import (
    CLOSE,
    HOLD,
    LONG,
    NO_TRADE,
    Killed,
    comparable,
    made_up_market,
    scripted_sim,
)
from tests.postgres.wire import Line
from tests.unit.sim.conftest import STOCK

# The last steps of the sim's two days.
FIRST_DAY_ENDS, SECOND_DAY_ENDS = 192, 288

# A trade on each day, and between them a full evaluation that opens nothing.
TWO_TRADES = {97: LONG, 100: CLOSE, 150: NO_TRADE, 200: LONG, 205: CLOSE}


@pytest.fixture
def crypto(setup_login):
    """The made-up market's crypto, with the snapshots the memory lookups read written."""
    market, measured = made_up_market()
    write(measured, setup_login)
    return market


def stopping_at(stop_step, error):
    """A `before` that raises `error` at `stop_step`."""

    def before(step):
        if step == stop_step:
            raise error

    return before


def saves_every_step(monkeypatch):
    """From here on a save is due at every step, whatever the rule: nothing else lets an agent's
    sim save more often than it should, for the sims that save once a day to be compared with."""
    monkeypatch.setattr(SaveRule, "due", lambda *_, **__: True)


# When it saves


@pytest.mark.parametrize(
    ("first_step", "last_step", "expected"),
    [
        (97, 288, [FIRST_DAY_ENDS, SECOND_DAY_ENDS]),
        # The sim's own first and last day may be cut short; its last step always saves.
        (150, 250, [FIRST_DAY_ENDS, 250]),
        (150, 160, [160]),
    ],
)
def test_a_sim_without_memory_saves_only_at_each_sim_days_last_step(
    sim_db, crypto, first_step, last_step, expected
):
    sim = scripted_sim(sim_db.connection, crypto, TWO_TRADES, first_step, last_step)

    sim.run()

    assert sim.saves == expected
    row = sim.store.sim(sim.sim_id)
    assert (row["STATUS"], row["LAST_COMPLETED_STEP"]) == ("finished", last_step)


def test_a_day_whose_last_steps_have_no_bar_is_saved_at_the_last_step_run(sim_db):
    """The stock's last bar of the first day is at step 176: steps 177 to 192 are skipped."""
    market, _ = made_up_market(STOCK)
    sim = scripted_sim(sim_db.connection, market, {})

    sim.run()

    assert sim.saves == [176, SECOND_DAY_ENDS]


def test_saving_once_a_day_stores_what_saving_every_step_stores(
    sim_db, setup_login, crypto, monkeypatch
):
    once_a_day = scripted_sim(sim_db.connection, crypto, TWO_TRADES)
    once_a_day.run()
    saves_every_step(monkeypatch)
    every_step = scripted_sim(sim_db.connection, crypto, TWO_TRADES)
    every_step.run()

    assert (len(once_a_day.saves), len(every_step.saves)) == (2, 192)
    assert comparable(setup_login, once_a_day.sim_id) == comparable(
        setup_login, every_step.sim_id
    )


def test_a_sim_with_memory_also_saves_at_once_when_outcomes_become_known(
    sim_db, memory_db, setup_login, crypto
):
    # Decided at 97, the trade is closed by the review at 98, carried out at 99: the full
    # evaluation's outcomes are known from 99, the review's from its day's end. The last outcome
    # of the no trade at 190, the price 4 bars later, is known at 194.
    script = {97: LONG, 98: CLOSE, 190: NO_TRADE}
    sim = scripted_sim(sim_db.connection, crypto, script, memory_db=memory_db)

    sim.run()

    known = sim.outcome_steps(setup_login)
    assert known.decisions == {99, FIRST_DAY_ENDS, 194}
    assert known.decisions | {SECOND_DAY_ENDS} <= set(sim.saves)
    # A step that taught memory nothing waits for its day's end.
    assert set(sim.saves) <= known.outcomes | {FIRST_DAY_ENDS, SECOND_DAY_ENDS}


# Full evaluations that open nothing and ask memory all along, a few trades among them.
BUSY = (
    {step: NO_TRADE for step in range(104, SECOND_DAY_ENDS, 6)}
    | {97: LONG, 98: CLOSE, 100: NO_TRADE}
    | {121: LONG, 124: HOLD, 128: CLOSE}
    | {step: NO_TRADE for step in range(192, 200)}
)
# The trade decided at 189 is closed by the review at 190, carried out at 191: its full evaluation
# is complete from then. Its price 4 bars later is known only at 193, when no decision becomes
# complete, and the recall at 194 shows it.
LATE_PRICE = {189: LONG, 190: CLOSE, 194: NO_TRADE, 195: NO_TRADE}


@pytest.mark.parametrize("script", [BUSY, LATE_PRICE], ids=["busy", "late price"])
def test_a_sim_with_memory_recalls_what_it_would_have_recalled_saving_every_step(
    sim_db, memory_db, setup_login, crypto, monkeypatch, script
):
    once_a_day = scripted_sim(sim_db.connection, crypto, script, memory_db=memory_db)
    once_a_day.run()
    saves_every_step(monkeypatch)
    every_step = scripted_sim(sim_db.connection, crypto, script, memory_db=memory_db)
    every_step.run()

    assert once_a_day.recalled == every_step.recalled
    assert comparable(setup_login, once_a_day.sim_id) == comparable(
        setup_login, every_step.sim_id
    )
    # It did recall episodes, the price known at 193 included, and did save less often.
    [read] = [r for r in every_step.recalled if (r.step, r.asked) == (194, "read")]
    assert all(episode["prices"] for episode in read.shown["episodes"])
    assert len(every_step.saves) == 192
    assert len(once_a_day.saves) < 192 / 2


def test_an_episode_of_a_copied_memory_shows_its_own_trade_whenever_the_sim_saves(
    sim_db, memory_db, crypto, monkeypatch
):
    """Two sims' trades share a position number, since each sim numbers its own from 1: the
    copied trade's story, asked for while the new trade is open, holds none of its steps."""
    earlier = scripted_sim(
        sim_db.connection,
        crypto,
        {97: LONG, 100: HOLD, 105: CLOSE},
        97,
        FIRST_DAY_ENDS,
    )
    earlier.run()

    def starting_from_it():
        sim = scripted_sim(
            sim_db.connection,
            crypto,
            {193: LONG, 200: HOLD, 210: CLOSE},
            193,
            SECOND_DAY_ENDS,
            memory_db,
            memory_from=earlier.sim_id,
        )
        sim.run()
        return sim

    once_a_day = starting_from_it()
    saves_every_step(monkeypatch)
    every_step = starting_from_it()

    for sim in (once_a_day, every_step):
        [read] = [r for r in sim.recalled if (r.step, r.asked) == (200, "read")]
        copied = read.shown["episodes"]
        assert copied, "the review at 200 recalls the earlier sim's reviews"
        # One step for each bar the earlier trade was open and looked at: 98 to 105.
        assert [len(episode["journal"]) for episode in copied] == [8] * len(copied)
    assert once_a_day.recalled == every_step.recalled


def test_a_one_day_sim_hardly_waits_for_a_far_away_database(sim_db, crypto):
    """Every answer reaches the sim 0.1 seconds late. One save in the day's 96 steps is about
    0.001 seconds of waiting a step; a save at every step would be 0.1."""
    lines = []
    with Line(delay=0.1) as line:
        far_db = database("sim", env_through(line.port))
        sim = scripted_sim(far_db.connection, crypto, TWO_TRADES, 97, FIRST_DAY_ENDS)
        sim.run(report=lines.append)
        far_db.close()

    [average] = [text for text in lines if text.startswith("Timing, average")]
    assert float(re.search(r"database (\d+\.\d+)", average)[1]) <= 0.02, average


# Stopped partway


def assert_ended_like(never_stopped, sim, con, orders):
    """The sim, stopped and carried on, ended with the records of the one never stopped, its
    `orders` orders among them: none missing, none twice."""
    assert sim.store.sim(sim.sim_id)["STATUS"] == "finished"
    assert comparable(con, sim.sim_id) == comparable(con, never_stopped.sim_id)
    assert sim.store.duplicate_ids(sim.sim_id) == {}
    assert len(sim.orders(con)) == len(set(sim.orders(con))) == orders


@pytest.mark.parametrize(
    ("error", "status", "stop_reason"),
    [
        (Killed(), "running", None),  # a crash: the sim's row never hears of it
        (JevFailed("made-up failure"), "stopped", "Jev failed"),
        (KeyboardInterrupt(), "stopped", "stopped by hand"),
    ],
)
def test_a_stop_loses_the_steps_since_the_last_save_and_the_sim_carries_on_from_it(
    sim_db, setup_login, crypto, error, status, stop_reason
):
    """Stopped at step 202, with the second day's trade open: nothing of that day was saved, and
    no save is made on the way out. Carried on, the day is run again from its first step."""
    never_stopped = scripted_sim(sim_db.connection, crypto, TWO_TRADES)
    never_stopped.run()
    sim = scripted_sim(sim_db.connection, crypto, TWO_TRADES)

    with pytest.raises(type(error)):
        sim.run(before=stopping_at(202, error))

    row = sim.store.sim(sim.sim_id)
    assert sim.saves == [FIRST_DAY_ENDS]
    assert row["LAST_COMPLETED_STEP"] == FIRST_DAY_ENDS
    assert (row["STATUS"], row["STOP_REASON"]) == (status, stop_reason)
    assert sim.last_call_stored(setup_login) == FIRST_DAY_ENDS

    sim.run()

    assert_ended_like(never_stopped, sim, setup_login, orders=4)
    assert sim.events(setup_login) == [("restarted", FIRST_DAY_ENDS + 1)]


def test_a_sim_killed_before_its_first_save_starts_over(sim_db, setup_login, crypto):
    # The first day's trade is closed by then, but its orders were never saved.
    never_stopped = scripted_sim(sim_db.connection, crypto, TWO_TRADES)
    never_stopped.run()
    sim = scripted_sim(sim_db.connection, crypto, TWO_TRADES)

    with pytest.raises(Killed):
        sim.run(before=stopping_at(110, Killed()))

    assert sim.store.sim(sim.sim_id)["LAST_COMPLETED_STEP"] is None
    assert sim.orders(setup_login) == []

    sim.run()

    assert_ended_like(never_stopped, sim, setup_login, orders=4)


def test_a_failing_llm_loses_the_steps_since_the_last_save(
    sim_db, memory_db, setup_login, crypto
):
    # The LLM is first asked at 250 about the trade of the first day. Nothing was learned on the
    # second day before that, so none of its steps was saved.
    script = {97: LONG, 100: CLOSE, 250: LONG, 260: CLOSE}
    never_stopped = scripted_sim(sim_db.connection, crypto, script, memory_db=memory_db)
    never_stopped.run()
    sim = scripted_sim(sim_db.connection, crypto, script, memory_db=memory_db)

    with pytest.raises(LlmFailed):
        sim.run(before_selecting=stopping_at(250, LlmFailed("made-up failure")))

    row = sim.store.sim(sim.sim_id)
    assert row["LAST_COMPLETED_STEP"] == FIRST_DAY_ENDS
    assert (row["STATUS"], row["STOP_REASON"]) == ("stopped", "LLM failed")
    assert sim.last_call_stored(setup_login) == FIRST_DAY_ENDS

    sim.run()

    assert_ended_like(never_stopped, sim, setup_login, orders=4)


def test_a_sim_with_memory_killed_mid_day_carries_on_from_its_save_at_known_outcomes(
    sim_db, memory_db, setup_login, crypto
):
    # The trade decided at 97 closes at 99; the last prices learned before the day's end, 4 bars
    # after its review at 98, come at 102. The long decided at 148 is an order waiting, not
    # saved, when the program dies at 149.
    script = {97: LONG, 98: CLOSE, 148: LONG, 160: CLOSE}
    never_stopped = scripted_sim(
        sim_db.connection, crypto, script, 97, FIRST_DAY_ENDS, memory_db
    )
    never_stopped.run()
    sim = scripted_sim(sim_db.connection, crypto, script, 97, FIRST_DAY_ENDS, memory_db)

    with pytest.raises(Killed):
        sim.run(before=stopping_at(149, Killed()))

    assert 99 <= sim.store.sim(sim.sim_id)["LAST_COMPLETED_STEP"] <= 102

    sim.run()

    assert_ended_like(never_stopped, sim, setup_login, orders=4)


def test_the_spending_cap_is_checked_at_every_step_with_the_costs_not_saved_yet(
    sim_db, setup_login, crypto
):
    """Each step's one check costs a tenth of a cent, so the 150th, at step 246, takes the
    spending past a cap of 14.95 cents: 96 steps' costs saved, 54 not saved yet. The sim stops
    there, saving what it spent."""
    sim = scripted_sim(sim_db.connection, crypto, {}, cost=0.001, spending_cap=0.1495)

    result = sim.run()

    row = sim.store.sim(sim.sim_id)
    assert sim.saves == [FIRST_DAY_ENDS, 246]
    assert result.stopped_by_cap
    assert (row["STATUS"], row["STOP_REASON"]) == ("stopped", "spending cap")
    assert sim.store.spent(sim.sim_id) == pytest.approx(0.150)
    assert sim.events(setup_login) == [("spending cap reached", 246)]
