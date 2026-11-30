"""Calls for different assets at the same time (spec appendix 11, section 5): what a step asks, in
which order it acts on the answers, and what a failed call or the spending cap still does.

The sims run on steps 151 to 174, where the stock and the crypto asset both have a bar that Jev
is asked about. `Arranged` sits between the agent and the fake Jev, so a test decides which call
waits for which.
"""

import threading
import time

import pytest

from jev_trader.broker import AssetClass, Bar, Broker, Direction
from jev_trader.broker.config import load_stop_price_settings, load_trading_costs
from jev_trader.jev.client import JevFailed
from jev_trader.llm.selection import (
    FAILED_REPLY_EVENT,
    Event,
    Selection,
    StandInSelector,
)
from jev_trader.risk import load_risk_profile
from jev_trader.sim.runner import run_sim
from jev_trader.sim.store import InMemorySimStore, StopReason
from jev_trader.sim.timing import Part, StepTimer
from tests.unit.sim.test_agent_with_memory_wiring import (
    PAST,
    fake_memory,
    sim_with_memory,
)
from tests.unit.sim.test_agent_without_memory import (
    CRYPTO,
    STOCK,
    fake_jev,
    practice,
    with_snapshots,
)

FIRST, LAST = 151, 174
WAIT = 10  # seconds a call waits for another before the test fails


def asset_of(request) -> str:
    return STOCK if f"# The asset: {STOCK}" in request.background else CRYPTO


class Arranged:
    """Jev, with `before(asset, request)` run before each call."""

    def __init__(self, jev, before):
        self._jev, self._before = jev, before

    def ask(self, request):
        self._before(asset_of(request), request)
        return self._jev.ask(request)


class OnePerAsset:
    """Jev, answering about each asset with a client of its own."""

    def __init__(self, clients):
        self._clients = clients

    def ask(self, request):
        return self._clients[asset_of(request)].ask(request)


@pytest.fixture
def both_market(market):
    return with_snapshots(market)


def run(market, jev, **changes):
    store = InMemorySimStore()
    changes = {"first_step": FIRST, "last_step": LAST, **changes}
    sim_id = practice(store, market, **changes)
    run_sim(store, market, sim_id, jev=jev)
    return store, sim_id


def without_times(rows):
    varies = ("CALLED_AT", "LATENCY_SECONDS")
    return {
        table: [{k: v for k, v in r.items() if k not in varies} for r in kept]
        for table, kept in rows.items()
    }


def test_two_assets_are_asked_about_at_the_same_time(both_market):
    meeting = threading.Barrier(2)
    jev, sent = fake_jev()
    together = Arranged(jev, lambda asset, request: meeting.wait(WAIT))

    run(both_market, together)  # one after another, the first call would wait in vain

    assert len(sent) == 2 * (LAST - FIRST + 1)


def test_a_question_about_an_asset_waits_for_that_assets_own_answer(both_market):
    order = []
    jev, _ = fake_jev(lambda n: 0.9, pick={"long_tight_stop": 1.0})
    noted = Arranged(
        jev, lambda asset, request: order.append((asset, next(iter(request.questions))))
    )

    run(both_market, noted, last_step=FIRST)

    for asset in (STOCK, CRYPTO):
        mine = [name for a, name in order if a == asset]
        assert [name.split("_")[0] for name in mine] == ["screen", "pick", "size"]


def test_the_records_do_not_depend_on_which_answer_came_first(both_market):
    def answers():
        return fake_jev(
            lambda n: 0.9,
            pick={"long_tight_stop": 1.0},
            position_screen=lambda n: 0.9,
            action={"add": 1.0},
        )[0]

    def slow(slower):
        return lambda asset, request: time.sleep(0.02 if asset == slower else 0)

    kept = []
    for slower in (STOCK, CRYPTO):
        store, sim_id = run(both_market, Arranged(answers(), slow(slower)))
        kept.append(without_times(store.all_rows(sim_id)))

    assert kept[0] == kept[1]
    # Orders are numbered in the assets' order, as when they were asked one after another.
    entries = [o for o in kept[0]["SIM.ORDERS"] if o["STEP_DECIDED"] == FIRST]
    entries.sort(key=lambda o: int(o["ID"].split("-")[-1]))
    decided_for = [o["DECISION"].split("-")[-1] for o in entries]
    assert decided_for == [STOCK, CRYPTO]


def test_an_order_placed_changes_nothing_another_asset_is_asked():
    # Why the calls may go together: a $2,000 buy moves money only at its asset's next bar.
    broker = Broker(
        cash=10_000.0,
        asset_classes={STOCK: AssetClass.STOCK, CRYPTO: AssetClass.CRYPTO},
        costs=load_trading_costs(),
        stop_settings=load_stop_price_settings(),
        risk=load_risk_profile(),
    )
    for asset in (STOCK, CRYPTO):
        broker.on_bar(asset, Bar(FIRST, 100.0, 100.0, 100.0, 100.0))
    broker.check_account(FIRST)

    def asked_from():
        return (
            broker.account_value(),
            broker.cash,
            broker.loan(),
            broker.exposure(),
            dict(broker.positions),
            broker.entry_blocked_by(CRYPTO),
        )

    before = asked_from()
    broker.enter(STOCK, Direction.LONG, 2_000.0, 99.5, FIRST, bars_left=20)

    assert asked_from() == before


def test_what_is_asked_about_one_asset_is_the_same_whatever_the_other_decides(
    both_market,
):
    asked = []
    for stock_screen in (0.9, 0.3):  # the stock bought, or not
        stock, _ = fake_jev(lambda n, a=stock_screen: a, pick={"long_tight_stop": 1.0})
        crypto, sent = fake_jev(lambda n: 0.9, pick={"short_tight_stop": 1.0})
        jev = OnePerAsset({STOCK: stock, CRYPTO: crypto})
        run(both_market, jev, last_step=FIRST)
        asked.append([(b["state"], b["questions"]) for b in sent])

    assert asked[0] == asked[1]
    assert len(asked[0]) == 3  # screen, pick, size


@pytest.mark.parametrize("failing", [STOCK, CRYPTO])
def test_a_call_that_fails_stops_the_sim_with_nothing_of_the_step_stored(
    both_market, failing
):
    both_asked = threading.Barrier(2)
    asked_of_the_other = []

    def fails(asset, request):
        if asset != failing:
            asked_of_the_other.append(next(iter(request.questions)))
            both_asked.wait(WAIT)
            time.sleep(0.2)  # the other call fails while this one is under way
            return
        both_asked.wait(WAIT)
        raise JevFailed("made-up failure")

    jev, _ = fake_jev(lambda n: 0.9, pick={"long_tight_stop": 1.0})
    store = InMemorySimStore()
    sim_id = practice(store, both_market, first_step=FIRST, last_step=LAST)

    with pytest.raises(JevFailed, match="made-up failure"):
        run_sim(store, both_market, sim_id, jev=Arranged(jev, fails))

    sim = store.sim(sim_id)
    assert (sim["STATUS"], sim["STOP_REASON"]) == ("stopped", StopReason.JEV_FAILED)
    assert not any(store.all_rows(sim_id).values())
    # The call under way finishes, but no further question is asked about that asset.
    assert asked_of_the_other == ["screen"]


def test_an_llm_selection_under_way_stops_at_its_next_lookup_once_a_call_failed(
    both_market,
):
    selecting = threading.Event()
    lookups_made = []

    class LooksOn(StandInSelector):
        def select(self, situation, lookups, first_search):
            selecting.set()
            for _ in range(50):  # up to 5 seconds of looking further
                time.sleep(0.1)
                lookups.search()
                lookups_made.append(situation.asset)
            return super().select(situation, lookups, first_search)

    def fails(asset, request):
        if asset == STOCK:
            selecting.wait(WAIT)
            raise JevFailed("made-up failure")

    store = InMemorySimStore()
    sim_id = sim_with_memory(store, both_market)
    store.sims[sim_id].update(FIRST_STEP=FIRST, LAST_STEP=FIRST)
    lookups_at, _ = fake_memory([PAST])
    jev, _ = fake_jev(lambda n: 0.9)

    with pytest.raises(JevFailed, match="made-up failure"):
        run_sim(
            store,
            both_market,
            sim_id,
            jev=Arranged(jev, fails),
            lookups_at=lookups_at,
            selector=LooksOn(),
        )

    assert len(lookups_made) < 50


def test_a_sim_stopped_by_a_failed_call_resumes_to_the_same_records(both_market):
    def answers():
        return fake_jev(lambda n: 0.9, pick={"long_tight_stop": 1.0})[0]

    expected, expected_id = run(both_market, answers())
    store = InMemorySimStore()
    sim_id = practice(store, both_market, first_step=FIRST, last_step=LAST)
    calls = []

    def fails_once(asset, request):
        calls.append(asset)
        if asset == CRYPTO and calls.count(CRYPTO) == 9:
            raise JevFailed("made-up failure")

    with pytest.raises(JevFailed):
        run_sim(store, both_market, sim_id, jev=Arranged(answers(), fails_once))
    run_sim(store, both_market, sim_id, jev=answers())

    got = without_times(store.all_rows(sim_id))
    want = without_times(expected.all_rows(expected_id))
    for table in ("SIM.ORDERS", "MEMORY.DECISIONS", "MEMORY.OUTCOMES"):
        assert got[table] == want[table]


def test_the_spending_cap_counts_every_call_made_at_the_same_time(both_market):
    # A million tokens read cost $0.042 a call: two calls reach $0.08 in the first step.
    jev, sent = fake_jev(tokens=1_000_000)

    store = InMemorySimStore()
    sim_id = practice(store, both_market, first_step=FIRST, last_step=LAST)
    store.sims[sim_id]["SPENDING_CAP"] = 0.08

    run_sim(store, both_market, sim_id, jev=jev)

    sim = store.sim(sim_id)
    assert (sim["STATUS"], sim["STOP_REASON"]) == ("stopped", StopReason.SPENDING_CAP)
    assert sim["LAST_COMPLETED_STEP"] == FIRST
    assert len(sent) == len(store.rows("SIM.CALLS", sim_id)) == 2


def test_llm_calls_go_together_and_their_events_are_numbered_in_the_assets_order(
    both_market,
):
    meeting = threading.Barrier(2)

    class MeetsOnce(StandInSelector):
        def select(self, situation, lookups, first_search):
            meeting.wait(WAIT)
            time.sleep(0.05 if situation.asset == STOCK else 0)  # the crypto ends first
            event = Event(FAILED_REPLY_EVENT, {"asset": situation.asset})
            return Selection(episode_ids=(), note="", events=(event,))

    store = InMemorySimStore()
    sim_id = sim_with_memory(store, both_market)
    store.sims[sim_id].update(FIRST_STEP=FIRST, LAST_STEP=FIRST)
    lookups_at, _ = fake_memory([PAST])
    jev, _ = fake_jev(lambda n: 0.9)

    run_sim(
        store,
        both_market,
        sim_id,
        jev=jev,
        lookups_at=lookups_at,
        selector=MeetsOnce(),
    )

    events = store.rows("SIM.SIM_EVENTS", sim_id)
    assert [(e["ID"].split("-")[-1], e["DETAILS"]["asset"]) for e in events] == [
        ("1", STOCK),
        ("2", CRYPTO),
    ]


def test_time_two_calls_are_both_under_way_is_counted_once():
    # Two calls of 1 second at the same time take the step 1 second, not 2.
    now = [0.0]
    timer = StepTimer(lambda: now[0])
    under_way, answer = threading.Barrier(3), threading.Event()

    class Service:
        def call(self):
            under_way.wait(WAIT)
            answer.wait(WAIT)

    timer.start()
    threads = [
        threading.Thread(target=timer.timed(Service(), part).call)
        for part in (Part.JEV, Part.MEMORY)
    ]
    for thread in threads:
        thread.start()
    under_way.wait(WAIT)
    now[0] = 1.0
    answer.set()
    for thread in threads:
        thread.join()
    timing = timer.finish(1)

    assert timing.total == 1.0
    # Shared between the two parts under way.
    assert timing.parts[Part.JEV] == timing.parts[Part.MEMORY] == 0.5
    assert timing.parts[Part.REST] == 0.0
