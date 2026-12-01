"""Starting a sim and running it to its last step (spec appendix 1, sections 1 and 6; appendix 6).

`plan_sim` works out the sim's cost estimate, spending cap and the row it would be stored as,
with every setting it will run with; `create_sim` has the one checker (`checker.py`) refuse it or
let it through, then stores that row. The API plans the sims of one start together and checks
them as a group (`jev_trader.api.sim_jobs`).
A sim with memory gets the sim its memory is copied from on its row (`MEMORY_FROM_SIM`): the one
asked for, or else the base memory.
`run_sim` runs it, or resumes it from its last completed step. A sim with memory that has stored
no step yet first has the memory rule checked again and gets its copy of that memory, in the same
write that marks it running (spec appendix 6, section 6). Then:

1. Each step where some asset has a bar (and always the first and last step): any midnight
   passed since the step before charges the night's borrow fees and loan interest; each asset
   with a bar gets it, so orders waiting for it are carried out at its open; the strategy
   decides; the broker checks the account. Steps where no asset has a bar are skipped.
2. At the last step every position is closed at its asset's last close (ADR 0009).
3. Everything the steps produced is stored when `SaveRule` says a save is due, with the sim's
   last completed step and the saved account (`store.SimStore.write_steps`): once a sim day
   (a build-up sim without memory: every 14 days), and, with memory, at once when memory may show
   more. The spending cap is checked at every step, with the costs not saved yet; a sim it stops saves the
   steps it paid for. A sim whose account is at zero or below, with nothing open and no order
   waiting, has nothing left to trade with: it saves and stops for good ("account at zero").
4. At the end, or where its account is at zero, the duplicate IDs are counted. Any: the sim is
   failed. None: it is finished (or stopped).

Each step reports its timing line, and the run the average of its steps (`timing.py`).

A sim that is killed, stopped by hand, or stopped because Jev or the LLM failed stored nothing
of the steps since its last save, and saves nothing on the way out: those steps' calls were paid
for, but their costs are not recorded. Run again, it brings back its account as it stood after its
last completed step (ADR 0013) and carries on from the next one, so it ends with the same records
as a sim that never stopped.

Choices the spec leaves to the build (appendix 1, "Not decided by any ticket"):

- The holding sim's purchases are decided at the sim's first step and carried out like any
  order, at each asset's next bar's open (a stock's next session if the first step is at
  night). Each asset's equal part is made smaller, down to the cent, to leave room for its
  commission or trading fee, so the holding sim never owes money and pays no loan interest.
- No nightly charge at the last step: by then every position is closed and nothing is owed.
"""

import math
import os
import subprocess
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from itertools import zip_longest
from pathlib import Path

from jev_trader.broker import (
    AssetClass,
    Bar,
    Broker,
    StopPriceSettings,
    TradingCosts,
    load_stop_price_settings,
    load_trading_costs,
)
from jev_trader.jev.client import JevClient, JevFailed, load_jev_settings
from jev_trader.jev.reading import Reading
from jev_trader.jobs import this_process
from jev_trader.llm.models import load_model_settings
from jev_trader.llm.selection import (
    LlmFailed,
    MemoryLookups,
    SelectionLimits,
    Selector,
    StandInSelector,
    standing_part,
)
from jev_trader.llm.settings import load_llm_settings
from jev_trader.llm.wording import prompt_version
from jev_trader.memory.bridge import LookupContext
from jev_trader.memory.outcomes import Outcomes
from jev_trader.risk import RiskProfile, load_risk_profile
from jev_trader.sim import records
from jev_trader.sim.agent import AgentWithMemory, AgentWithoutMemory
from jev_trader.sim.checker import (
    Planned,
    require_allowed,
    require_memory,
)
from jev_trader.sim.clock import day_of, midnights_between
from jev_trader.sim.market import Market
from jev_trader.sim.spending import (
    SpendingSettings,
    estimate_cost,
    load_spending_settings,
    spending_cap,
)
from jev_trader.sim.store import (
    SimStatus,
    SimStore,
    StepAlreadyWritten,
    StopReason,
    now,
)
from jev_trader.sim.timing import Part, StepTime, StepTimer, average_line
from jev_trader.sim.tracing import Tracing

REPO_ROOT = Path(__file__).resolve().parents[3]
# For a build-up sim that reads no memory: saving less often changes nothing it knows or does.
BUILD_UP_DAYS_PER_SAVE = 14


class DuplicateRecords(Exception):
    """The check at the end of a sim found record IDs stored more than once."""


@dataclass(frozen=True)
class SimRequest:
    dataset: int
    variant: str
    kind: str
    first_step: int
    last_step: int
    starting_value: float = 10_000.0
    market: str | None = None  # the test period's name, for a measurement sim
    random_seed: int = 0
    spending_cap: float | None = (
        None  # a practice sim's cap, if the developer raises it
    )
    # The sim whose memory a sim with memory starts from a copy of. None: the base memory.
    memory_from: int | None = None
    # The LLM a sim with memory uses, such as "claude-haiku-5-5", in any capitals. None: the
    # default (`config/llm.toml`).
    model: str | None = None


@dataclass(frozen=True)
class SimResult:
    sim_id: int
    ending_value: float
    steps_stored: int
    stopped_by_cap: bool = False
    account_at_zero: bool = False


@dataclass
class BuyHold:
    """Equal money into every asset at the first step, held to the last (appendix 1, section 6)."""

    first_step: int
    starting_value: float

    def after_step(
        self, step: int, broker: Broker, bars: dict[str, Bar]
    ) -> tuple[list[dict], dict[str, int]]:
        return [], {}  # holding decides nothing, so it has no episodes

    def on_step(
        self, step: int, broker: Broker, bars: dict[str, Bar]
    ) -> dict[str, list[dict]]:
        if step != self.first_step:
            return {}
        share = self.starting_value / len(broker.asset_classes)
        for asset, asset_class in sorted(broker.asset_classes.items()):
            if asset_class is AssetClass.STOCK:
                amount = share - broker.costs.stock_commission
            else:
                amount = share / (1 + broker.costs.crypto_trading_fee)
            broker.buy_and_hold(asset, _cents_down(amount), step)
        return {}


def _cents_down(amount: float) -> float:
    return math.floor(round(amount * 100, 6)) / 100


# Starting a sim


def settings_document(
    starting_value: float, variant: str = "buy_hold", llm: str | None = None
) -> dict:
    """Every setting the sim runs with, stored on its row so a resumed sim uses the same ones.

    The holding sim applies no risk profile and calls no model, so it stores neither. The agent's
    sims add their risk profile, how Jev is called, and the reading version; the agent with memory
    also its LLM, `llm`, one setting naming provider and model (`"anthropic:claude-haiku-5-5"`),
    read back by `jev_trader.api.llm_names` (by default the default model's), the selection's
    limits and the prompt version.
    """
    costs = load_trading_costs()
    document = {
        "starting_value": starting_value,
        "risk_profile": None,
        "trading_costs": asdict(costs),
        "stop_prices": asdict(load_stop_price_settings()),
    }
    if variant != "buy_hold":
        risk = load_risk_profile()
        document["risk_profile"] = asdict(risk)
        document["jev"] = asdict(load_jev_settings())
        document["reading_version"] = Reading(costs, risk).version
    if variant == "memory_on":
        document["llm"] = {"model": llm or load_llm_settings().model}
        document["selection_limits"] = asdict(SelectionLimits())
        document["prompt_version"] = prompt_version()
    return document


def _risk_from(settings: dict) -> RiskProfile | None:
    stored = settings["risk_profile"]
    if stored is None:
        return None
    return RiskProfile(**{**stored, "size_buckets": tuple(stored["size_buckets"])})


def code_version() -> str:
    """The git commit the code came from, or "unknown" where git is not at hand.

    In the Python image there is no git: the image carries its commit in `CODE_VERSION`.
    """
    if version := os.environ.get("CODE_VERSION"):
        return version
    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


@dataclass(frozen=True)
class PlannedSim:
    """A sim worked out but not stored: what the checker checks, and its row but the code
    version (asking git takes a moment, and the form's check plans sims often)."""

    planned: Planned
    row: dict

    def store_in(self, store: SimStore) -> int:
        """Store the sim's row, with status created; returns its ID."""
        return store.create({**self.row, "CODE_VERSION": code_version()})


def create_sim(
    store: SimStore,
    market: Market,
    request: SimRequest,
    spending: SpendingSettings | None = None,
) -> int:
    """Work out the sim's estimate and cap, check it, and store its row with status created.

    Returns its ID. Raises `checker.Refused` with every reason it was refused, storing nothing.
    """
    spending = spending or load_spending_settings()
    sim = plan_sim(store, market, request, spending)
    require_allowed(sim.planned, market.dataset(request.dataset), store, spending)
    return sim.store_in(store)


def plan_sim(
    store: SimStore,
    market: Market,
    request: SimRequest,
    spending: SpendingSettings,
) -> PlannedSim:
    """Work out the sim's estimate, cap, memory and LLM, and the row it would be stored as.
    Checks nothing and stores nothing.

    The agent with memory gets the model asked for, in lower case, or else the default. A model
    not in `config/llm.toml` is kept as given for the checker to refuse."""
    models = load_model_settings()
    info = market.dataset(request.dataset)
    model = None
    if request.variant == "memory_on":
        model = (request.model or models.default_model).lower()
    llm = models.setting(model) if model in models.providers else model
    settings = settings_document(request.starting_value, request.variant, llm)
    estimate = 0.0
    if request.variant != "buy_hold":
        share = store.latest_tier_2_share()
        estimate = estimate_cost(
            request.variant,
            market.bar_count(info.dataset_id, request.first_step, request.last_step),
            spending.default_tier_2_share if share is None else share,
            settings["jev"]["dollars_per_million_tokens_read"],
            spending,
        )
    cap = spending_cap(
        request.variant, request.kind, estimate, request.spending_cap, spending
    )
    memory_from = request.memory_from
    if request.variant == "memory_on" and memory_from is None:
        memory_from = store.base_memory_sim(request.dataset)
    planned = Planned(
        dataset=request.dataset,
        variant=request.variant,
        kind=request.kind,
        first_step=request.first_step,
        last_step=request.last_step,
        starting_value=request.starting_value,
        spending_cap=cap,
        spending_cap_given=request.spending_cap,
        memory_from=memory_from,
        model=model,
    )
    row = {
        "DATASET": request.dataset,
        "KIND": request.kind,
        "VARIANT": request.variant,
        "MARKET": request.market,
        "FIRST_STEP": request.first_step,
        "LAST_STEP": request.last_step,
        "STARTING_VALUE": request.starting_value,
        "RANDOM_SEED": request.random_seed,
        "SETTINGS": settings,
        "ESTIMATED_COST": estimate,
        "SPENDING_CAP": cap,
        "MEMORY_FROM_SIM": memory_from,
    }
    return PlannedSim(planned, row)


# Running it


@dataclass
class StepBatch:
    """What the steps since the last save produced, waiting to be stored together."""

    steps: int = 0
    orders: dict[str, dict] = field(default_factory=dict)  # by ID: the latest row wins
    rows: dict[str, list[dict]] = field(
        default_factory=lambda: {
            "SIM.ACCOUNT_STEPS": [],
            "SIM.CHARGES": [],
            "SIM.SIM_EVENTS": [],
            "SIM.CALLS": [],
            "SIM.JEV_REQUESTS": [],
            "SIM.LLM_EXCHANGES": [],
            "MEMORY.DECISIONS": [],
            "MEMORY.OUTCOMES": [],
        }
    )
    # Decisions whose outcomes the steps made complete, with the step they are complete from.
    outcomes_known: dict[str, int] = field(default_factory=dict)

    def tables(self) -> dict[str, list[dict]]:
        return {"SIM.ORDERS": list(self.orders.values()), **self.rows}


@dataclass(frozen=True)
class SaveRule:
    """When a running sim saves (spec appendix 11, section 3): the one place that decides it.

    `due` is asked after each step, with the step after it (None at the sim's last step) and what
    the steps since the last save produced. A save is due at the last step run of each sim day (a
    day's last steps are skipped when no asset has a bar), the sim's last step included. A build-up
    sim without memory saves at the end of `days_per_save` days instead: the clock's days 1 to 14,
    15 to 28 and so on (decided on issue #272, later than the spec). With memory, a save is also due at once when
    memory may show more: a decision's outcomes became known, or one more price of a decision whose
    outcomes already were. The agent recalls its own decisions from what is saved, so it recalls
    what it would have recalled saving every step.

    `outcomes` is what the agent with memory waits to hear of its decisions (None without memory).
    `steps_per_write` replaces the rule by a count, for the holding sim.
    """

    outcomes: Outcomes | None = None
    steps_per_write: int | None = None
    days_per_save: int = 1

    def due(self, step: int, next_step: int | None, batch: StepBatch) -> bool:
        if next_step is None:
            return True
        if self.steps_per_write is not None:
            return batch.steps >= self.steps_per_write
        days_end = self._stretch_of(next_step) != self._stretch_of(step)
        return days_end or self._memory_shows_more(batch)

    def _stretch_of(self, step: int) -> int:
        """Which stretch of `days_per_save` days the step belongs to."""
        return (day_of(step) - 1) // self.days_per_save

    def _memory_shows_more(self, batch: StepBatch) -> bool:
        return self.outcomes is not None and any(
            self.outcomes.is_complete(row["DECISION"])
            for row in batch.rows["MEMORY.OUTCOMES"]
        )


def run_sim(
    store: SimStore,
    market: Market,
    sim_id: int,
    steps_per_write: int | None = None,
    report: Callable[[str], None] = lambda line: None,
    jev: JevClient | None = None,
    lookups_at: Callable[[LookupContext], MemoryLookups] | None = None,
    selector: Selector | None = None,
    tracing: Tracing | None = None,
    timer: StepTimer | None = None,
) -> SimResult:
    """Run the sim from its first step, or resume it after its last completed step.

    It saves when `SaveRule` says; `steps_per_write` has the holding sim save every so many
    steps instead. The agent's sims need `jev` and stop at their spending cap. A call to Jev
    that still fails after its retries stops the sim and raises `JevFailed`. The agent with memory
    also needs memory's lookups (`lookups_at`) and the LLM's selection step (`selector`; by default
    the stand-in, which selects none); an LLM that cannot be used stops the sim and raises
    `LlmFailed`. `tracing` sends a sample of full evaluations to LangSmith; by
    default the sim kind's sample, and only when the environment switches LangSmith on.
    `timer` times each step's calls to the database, Jev, the LLM and memory (`timing.py`).
    """
    timer = timer or StepTimer()
    store = timer.timed(store, Part.DATABASE)
    market = timer.timed(market, Part.DATABASE)
    if jev is not None:
        jev = timer.timed(jev, Part.JEV)
    if selector is not None:
        selector = timer.timed(selector, Part.LLM)
    if lookups_at is not None:
        lookups_at = _timed_lookups_at(lookups_at, timer)

    sim = store.sim(sim_id)
    if sim["STATUS"] == SimStatus.FINISHED:
        raise ValueError(f"sim {sim_id} is finished: code writes nothing more to it")
    is_agent = sim["VARIANT"] != "buy_hold"
    if is_agent and jev is None:
        raise ValueError(f"the {sim['VARIANT']} variant needs a Jev client")
    with_memory = sim["VARIANT"] == "memory_on"
    if with_memory and lookups_at is None:
        raise ValueError("the memory_on variant needs memory's lookups")
    if is_agent and steps_per_write is not None:
        raise ValueError(
            "steps_per_write is for the holding sim: SaveRule decides when the agent's sims save"
        )
    if sim.get("STOP_REASON") == StopReason.ACCOUNT_AT_ZERO:
        raise ValueError(
            f"sim {sim_id} stopped because its account is at zero: it has nothing left to "
            "trade with, so it cannot carry on"
        )
    info = market.dataset(sim["DATASET"])
    first_step, last_step = sim["FIRST_STEP"], sim["LAST_STEP"]
    settings = sim["SETTINGS"]
    costs = TradingCosts(**settings["trading_costs"])
    stops = StopPriceSettings(
        multiples=tuple(settings["stop_prices"]["multiples"]),
        distance_cap=settings["stop_prices"]["distance_cap"],
    )
    risk = _risk_from(settings)
    cap = sim.get("SPENDING_CAP")
    spent = store.spent(sim_id) if is_agent else 0.0
    if cap is not None and spent >= cap:
        raise ValueError(
            f"sim {sim_id} has spent ${spent:.4f} of its ${cap:.2f} cap: "
            "it needs a higher cap to carry on"
        )
    strategy = BuyHold(first_step, sim["STARTING_VALUE"])
    if tracing is None:
        tracing = Tracing.for_kind(sim["KIND"]) if is_agent else Tracing()
    if is_agent:
        reading = Reading(costs, risk)
        if reading.version != settings["reading_version"]:
            raise ValueError(
                f"sim {sim_id} started on reading version {settings['reading_version']}, "
                f"and the wording is now {reading.version}: it cannot carry on"
            )
        store.save_reading(reading.version, reading.opening)
        if with_memory:
            version, system_prompts, tools = standing_part(
                SelectionLimits(**settings["selection_limits"]),
                list(market.playbook(info.dataset_id)),
            )
            if version != settings["prompt_version"]:
                raise ValueError(
                    f"sim {sim_id} started on prompt version {settings['prompt_version']}, "
                    f"and the LLM's wording is now {version}: it cannot carry on"
                )
            store.save_prompt(version, system_prompts, tools)
        agent_arguments = (
            sim_id,
            info.dataset_id,
            last_step,
            market,
            jev,
            reading,
            stops,
            sim["RANDOM_SEED"],
        )
        if with_memory:
            strategy = AgentWithMemory(
                *agent_arguments,
                lookups_at=lookups_at,
                selector=selector or StandInSelector(),
                tracing=tracing,
            )
        else:
            strategy = AgentWithoutMemory(*agent_arguments, tracing=tracing)

    last_completed = sim["LAST_COMPLETED_STEP"]
    if last_completed is None:
        broker = Broker(
            cash=sim["STARTING_VALUE"],
            asset_classes=dict(info.assets),
            costs=costs,
            stop_settings=stops,
            risk=risk,
        )
        start, previous = first_step, first_step
    else:
        broker = Broker.from_state(
            sim["ACCOUNT_STATE"], dict(info.assets), costs, stops, risk
        )
        if is_agent:
            strategy.restore(sim["ACCOUNT_STATE"].get("agent"))
        start, previous = last_completed + 1, last_completed
        report(f"Resuming sim {sim_id} after step {last_completed}.")

    running = {
        "STATUS": str(SimStatus.RUNNING),
        "STOP_REASON": None,
        "FAILURE_REASON": None,
        "RUNNING_ON": this_process(),
        "STARTED_AT": now(),  # when the job last started: a resumed sim is not yet quiet
    }
    memory_from = sim.get("MEMORY_FROM_SIM")
    if last_completed is None and memory_from is not None:
        # Its memory is copied in the same write that marks it running (spec appendix 6,
        # section 6), after the checker's memory rule has been run again.
        require_memory(sim, store)
        store.start_with_memory(sim_id, memory_from, **running)
        report(f"Sim {sim_id} starts from a copy of sim {memory_from}'s memory.")
    else:
        store.update(sim_id, **running)
    save_rule = SaveRule(
        strategy.outcomes if with_memory else None,
        steps_per_write,
        days_per_save(sim),
    )
    batch = StepBatch()
    if last_completed is not None and start <= last_step:
        batch.rows["SIM.SIM_EVENTS"].append(
            records.event_row(
                sim_id, start, "restarted", 1, {"after_step": last_completed}
            )
        )
    steps_stored = 0
    times: list[StepTime] = []
    account_at_zero = False

    try:
        bars_by_step = (
            market.bars(info.dataset_id, start, last_step) if start <= last_step else {}
        )
        steps = sorted(
            set(bars_by_step)
            | ({first_step} if last_completed is None else set())
            | ({last_step} if start <= last_step else set())
        )
        for step, next_step in zip_longest(steps, steps[1:]):
            timer.start()
            calls_before = len(batch.rows["SIM.CALLS"])
            with tracing.off():  # only a full evaluation opens a trace
                run_step(
                    sim_id,
                    step,
                    previous,
                    last_step,
                    broker,
                    strategy,
                    bars_by_step.get(step, {}),
                    batch,
                )
            previous = step
            spent += sum(r["COST_USD"] for r in batch.rows["SIM.CALLS"][calls_before:])
            account_at_zero = step != last_step and _is_at_zero(broker)
            # Not the cap's stop: no higher cap carries on a sim with no money left.
            cap_reached = (
                cap is not None
                and spent >= cap
                and step != last_step
                and not account_at_zero
            )
            if account_at_zero or cap_reached or save_rule.due(step, next_step, batch):
                if cap_reached:
                    batch.rows["SIM.SIM_EVENTS"].append(
                        records.event_row(
                            sim_id,
                            step,
                            "spending cap reached",
                            1,
                            {"spent": spent, "cap": cap},
                        )
                    )
                if account_at_zero:
                    batch.rows["SIM.SIM_EVENTS"].append(
                        records.event_row(
                            sim_id,
                            step,
                            "account at zero",
                            1,
                            {"account_value": broker.account_value()},
                        )
                    )
                state = broker.state()
                if is_agent:  # each open position's situation at entry and journal
                    state["agent"] = strategy.state()
                store.write_steps(
                    sim_id,
                    last_completed,
                    step,
                    batch.tables(),
                    state,
                    batch.outcomes_known,
                )
                last_completed, steps_stored = step, steps_stored + batch.steps
                batch = StepBatch()
                report(f"Stored up to step {step} of {last_step}.")
            times.append(timer.finish(step))
            report(times[-1].line())
            if account_at_zero:
                break
            if cap_reached:
                report(average_line(times))
                store.update(
                    sim_id,
                    STATUS=str(SimStatus.STOPPED),
                    STOP_REASON=str(StopReason.SPENDING_CAP),
                    STOPPED_BY_CAP=True,
                    ENDED_AT=now(),
                )
                return SimResult(sim_id, broker.account_value(), steps_stored, True)
    except StepAlreadyWritten:
        raise  # another copy is running it: leave its row alone
    except (JevFailed, LlmFailed) as error:
        reason = (
            StopReason.JEV_FAILED
            if isinstance(error, JevFailed)
            else StopReason.LLM_FAILED
        )
        store.update(
            sim_id,
            STATUS=str(SimStatus.STOPPED),
            STOP_REASON=str(reason),
            FAILURE_REASON=str(error),
            ENDED_AT=now(),
        )
        raise
    except KeyboardInterrupt:
        store.update(
            sim_id,
            STATUS=str(SimStatus.STOPPED),
            STOP_REASON=str(StopReason.STOPPED_BY_HAND),
            ENDED_AT=now(),
        )
        raise
    except Exception as error:
        store.update(
            sim_id,
            STATUS=str(SimStatus.FAILED),
            FAILURE_REASON=f"{type(error).__name__}: {error}",
            ENDED_AT=now(),
        )
        raise

    if times:
        report(average_line(times))
    duplicates = store.duplicate_ids(sim_id)
    if duplicates:
        found = ", ".join(f"{n} in {table}" for table, n in sorted(duplicates.items()))
        store.update(
            sim_id,
            STATUS=str(SimStatus.FAILED),
            FAILURE_REASON=f"record IDs stored more than once: {found}",
            ENDED_AT=now(),
        )
        raise DuplicateRecords(found)
    status, reason = (
        (SimStatus.STOPPED, StopReason.ACCOUNT_AT_ZERO)
        if account_at_zero
        else (SimStatus.FINISHED, StopReason.FINISHED)
    )
    store.update(sim_id, STATUS=str(status), STOP_REASON=str(reason), ENDED_AT=now())
    return SimResult(
        sim_id,
        broker.account_value(),
        steps_stored,
        account_at_zero=account_at_zero,
    )


def days_per_save(sim: dict) -> int:
    """How many sim days a sim's saves are apart (its row, `sim`)."""
    reads_none = sim["VARIANT"] == "memory_off"
    return BUILD_UP_DAYS_PER_SAVE if sim["KIND"] == "build-up" and reads_none else 1


def _is_at_zero(broker: Broker) -> bool:
    """The account is at zero or below and nothing open or waiting can change that. An open
    position is closed first: a forced close is due by then."""
    return (
        broker.account_value() <= 0
        and not broker.positions
        and not broker.waiting_orders
    )


def _timed_lookups_at(
    lookups_at: Callable[[LookupContext], MemoryLookups], timer: StepTimer
) -> Callable[[LookupContext], MemoryLookups]:
    """Memory's lookups for a moment, each call counted toward memory's part."""
    return lambda context: timer.timed(lookups_at(context), Part.MEMORY)


def run_step(
    sim_id: int,
    step: int,
    previous: int,
    last_step: int,
    broker: Broker,
    strategy: BuyHold | AgentWithoutMemory,
    bars: dict[str, Bar],
    batch: StepBatch,
) -> None:
    """One step, worked out in memory: its records go into `batch`."""
    waiting_before = {o.order_id for o in broker.waiting_orders}
    fills_before = len(broker.fills)
    cancelled_before = len(broker.cancelled_orders)
    charges_before = len(broker.charges)

    for midnight in midnights_between(previous, step):
        broker.charge_overnight(midnight)
    for asset in sorted(bars):
        broker.on_bar(asset, bars[asset])
    # The account is checked first, so the agent is not asked about a trade the limits now forbid.
    broker.check_account(step)
    for table, rows in strategy.on_step(step, broker, bars).items():
        batch.rows[table] += rows
    if step == last_step:
        broker.close_everything(step)
    learned, known = strategy.after_step(step, broker, bars)
    batch.rows["MEMORY.OUTCOMES"] += learned
    batch.outcomes_known.update(known)

    def position_of(asset: str) -> int | None:
        position = broker.positions.get(asset)
        return None if position is None else position.position_id

    for order in broker.waiting_orders:
        if order.order_id not in waiting_before:
            row = records.waiting_order_row(sim_id, order, position_of(order.asset))
            batch.orders[row["ID"]] = row
    for order in broker.cancelled_orders[cancelled_before:]:
        row = records.cancelled_order_row(sim_id, order, position_of(order.asset))
        batch.orders[row["ID"]] = row
    for fill in broker.fills[fills_before:]:
        row = records.filled_order_row(sim_id, fill)
        batch.orders[row["ID"]] = row
    batch.rows["SIM.CHARGES"] += [
        records.charge_row(sim_id, c) for c in broker.charges[charges_before:]
    ]
    batch.rows["SIM.ACCOUNT_STEPS"].append(records.account_row(sim_id, step, broker))
    batch.steps += 1
