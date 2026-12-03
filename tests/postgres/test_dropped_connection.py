"""A database that stops answering makes a clear error, not a program that waits forever.

During the measurement sims the database restarted several times, and every program's open
connection went dead without a sound: sims, the memory server and the API sat waiting for an
answer that never came. Each connection now carries time limits (`storage.postgres`, Time
limits), fails with an error naming the database, and opens again on the next use.

A line that dies in silence mid-statement is found by TCP keepalives, which only a real network
can show: on this computer the pretend line's own end answers them. These tests show the rest.
"""

import socket
import time

import pytest

from jev_trader.sim.runner import SimRequest, create_sim, run_sim
from jev_trader.sim.store import SimStatus
from jev_trader.storage import postgres
from tests.postgres.helpers import (
    LOCAL_ENV,
    LOCAL_HOST,
    TEST_DATABASE,
    database,
    env_through,
)
from tests.postgres.wire import Line


def one_connection(login: str, env: dict) -> postgres.OneConnection:
    return postgres.OneConnection(postgres.settings(login, TEST_DATABASE, env))


def test_every_statement_has_a_time_limit():
    connection = one_connection("api", LOCAL_ENV)
    with connection.cursor() as cursor:
        cursor.execute("SHOW statement_timeout")
        (limit,) = cursor.fetchone()
    connection.close()

    assert limit == f"{postgres.STATEMENT_SECONDS // 60}min"


def test_a_database_that_never_answers_fails_within_the_connect_limit_naming_it():
    # A listener that takes the connection and never says a word.
    silent = socket.create_server((LOCAL_HOST, 0))
    port = silent.getsockname()[1]
    connection = one_connection("api", env_through(port))
    try:
        began = time.monotonic()
        with (
            pytest.raises(postgres.DatabaseNotAnswering) as caught,
            connection.cursor() as cursor,
        ):
            cursor.execute("SELECT 1")
        took = time.monotonic() - began
    finally:
        silent.close()

    assert took < postgres.CONNECT_SECONDS + 5
    assert f"the database trading_agent_test at {LOCAL_HOST}:{port}" in str(
        caught.value
    )


def test_a_dropped_connection_fails_naming_the_database_and_the_next_use_reconnects():
    with Line() as line:
        connection = one_connection("api", env_through(line.port))
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")

        line.cut()  # the database restarts
        with (
            pytest.raises(postgres.DatabaseNotAnswering) as caught,
            connection.cursor() as cursor,
        ):
            cursor.execute("SELECT 1")
        with connection.cursor() as cursor:
            cursor.execute("SELECT 2")
            answer = cursor.fetchone()
        connection.close()

    assert "the database trading_agent_test" in str(caught.value)
    assert answer == (2,)
    assert line.connections == 2


def test_a_sim_whose_connection_drops_fails_with_the_reason_and_resumes(
    made_up_dataset,
):
    dataset_id = made_up_dataset(days=3, assets=2)
    with Line() as line:
        sim_db = database("sim", env_through(line.port))
        store, market = sim_db.sim_store(), sim_db.market()
        sim_id = create_sim(
            store, market, SimRequest(dataset_id, "buy_hold", "practice", 97, 288)
        )
        write_steps = store.write_steps
        saves = 0

        def dropped_at_the_second_save(*args, **kwargs):
            nonlocal saves
            saves += 1
            if saves == 2:
                line.cut()
            return write_steps(*args, **kwargs)

        store.write_steps = dropped_at_the_second_save
        with pytest.raises(postgres.DatabaseNotAnswering):
            run_sim(store, market, sim_id, steps_per_write=20)
        failed = store.sim(sim_id)

        store.write_steps = write_steps
        run_sim(store, market, sim_id, steps_per_write=20)
        finished = store.sim(sim_id)
        sim_db.close()

    assert failed["STATUS"] == str(SimStatus.FAILED)
    assert failed["FAILURE_REASON"].startswith(
        "DatabaseNotAnswering: the database trading_agent_test"
    )
    assert failed["LAST_COMPLETED_STEP"] is not None
    assert finished["STATUS"] == str(SimStatus.FINISHED)
