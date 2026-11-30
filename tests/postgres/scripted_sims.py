"""Agent sims whose every decision is written beforehand, saving to the local Postgres.

A made-up market (the unit tests' three-day dataset) and a Jev that answers from a script: what
to do at each step. Nothing here calls Jev or the LLM. The same script always gives the same sim,
also when the sim is carried on halfway, so two sims can be compared record by record.

Prices climb 10 cents a step from $100 at step 97, each bar opening and closing at the same
price. With memory, memory is the real one: the memory server's lookups, read as the memory login
from what the sim has saved. The LLM is replaced by a selector that picks the closest past
episodes found.
"""

import json
import re
from dataclasses import dataclass, field
from typing import NamedTuple

from jev_trader.broker import Bar
from jev_trader.dataset.snapshots import EMBEDDING_SIZE
from jev_trader.jev.client import JevReply
from jev_trader.llm.selection import Selection
from jev_trader.llm.wording import prompt_version
from jev_trader.memory.lookups import Lookups
from jev_trader.memory.search import Filters
from jev_trader.sim.market import InMemoryMarket, Snapshot
from jev_trader.sim.postgres_store import PostgresSimStore
from jev_trader.sim.runner import SimRequest, plan_sim, run_sim
from jev_trader.sim.spending import load_spending_settings
from tests.postgres.helpers import insert, records
from tests.unit.memory.conftest import MadeUpMemory, vector
from tests.unit.sim.conftest import (
    CRYPTO,
    DATASET,
    FIRST_STEP,
    LAST_STEP,
    STOCK,
    make_market,
)
from tests.unit.sim.test_agent_without_memory import PLAYBOOK, RATING, choice_answer

# What a script can say for a step. At a step it does not name, Jev says no to the screen or the
# position screen.
NO_TRADE = "no_trade"  # a full evaluation that picks no trade
LONG = "long"  # a full evaluation that opens a long
HOLD = "hold"  # a position review that holds
CLOSE = "close"  # a position review that closes

# The stock's session ends 16 steps before its day does (`conftest.stock_steps`).
_STEPS_AFTER_SESSION = 16


class Killed(BaseException):
    """The program dying: as at a real kill, the sim's own error handling does not run."""


def nothing_happens(step: int) -> None:
    """The usual `before`."""


class ScriptedJev:
    """Jev answering from `script` (step to what to do). Each step starts with one check (a
    screen or a position screen) of the one asset, the first at `first_step`; `before(step)` runs
    as it is asked, and may raise to stop the sim there."""

    def __init__(self, script, first_step, before=nothing_happens, cost=0.0):
        self.script, self.before, self.cost = script, before, cost
        self.step = first_step - 1

    def ask(self, request) -> JevReply:
        if {"screen", "position_screen"} & request.questions.keys():
            self.step += 1
            self.before(self.step)
        answers = {n: self._answer(n, q) for n, q in request.questions.items()}
        body = json.dumps({"answers": answers})
        return JevReply(body, "jev-1", 1000, 20, self.cost, 0.1, 0)

    def _answer(self, name, question) -> dict:
        do = self.script.get(self.step)
        if name in ("screen", "position_screen"):
            return {"type": "noul", "noul": 0.3 if do is None else 0.9}
        if question["type"] == "noul":
            return {"type": "noul", "noul": 0.8}
        if question["type"] == "score":
            return RATING
        if name.startswith("pick"):
            choice = "long_tight_stop" if do == LONG else "no_trade"
        elif name.startswith("action"):
            choice = do
        else:
            choice = "size_40_percent"
        return choice_answer(question["criteria"], {choice: 1.0})


class ClosestThree:
    """The LLM's stand-in: selects the three closest episodes found. `before(step)` may raise."""

    def __init__(self, before=nothing_happens):
        self.before = before

    def select(self, situation, lookups, first_search) -> Selection:
        self.before(situation.step)
        ids = [found.episode.id for found in first_search.episodes]
        return Selection(
            episode_ids=tuple(ids[:3]),
            note="the closest three",
            prompt_version=prompt_version(),
        )


class Recall(NamedTuple):
    step: int
    asked: str
    shown: dict  # the answer, with record IDs written without the sim


class RecallingLookups:
    """Memory's lookups for one moment, each answer added to `recalled` as it is handed out."""

    def __init__(self, lookups, context, recalled):
        self.lookups, self.at, self.recalled = lookups, context, recalled

    def _noted(self, asked, answer):
        shown = _without_sim(answer.model_dump(), self.at.sim)
        self.recalled.append(Recall(self.at.step, asked, shown))
        return answer

    def search(self, **filters):
        at = self.at
        found = self.lookups.search(
            at.sim,
            at.step,
            at.asset,
            at.job,
            Filters(**filters),
            at.position_direction,
        )
        return self._noted("search", found)

    def read(self, episode_ids):
        found = self.lookups.read(self.at.sim, self.at.step, episode_ids)
        return self._noted("read", found)

    def track_record(self, pattern, direction):
        at = self.at
        found = self.lookups.track_record(at.sim, at.step, at.asset, pattern, direction)
        return self._noted(f"track record of {pattern}, {direction}", found)


def _without_sim(value, sim: int):
    """`value` as plain data, its record IDs written without the sim that made them."""
    text = json.dumps(value, default=str, sort_keys=True)
    return json.loads(re.sub(rf"\b{sim}-(?=\d+-ASSET)", "", text))


def comparable(con, sim_id: int) -> dict:
    """Every record of a sim but its events: equal for two sims that did the same things at the
    same steps. Left out: the sim's ID, and the real time a call was made at."""
    found = {}
    for table, rows in records(con, sim_id).items():
        kept = [
            {n: v for n, v in row.items() if n not in ("first_written_by", "called_at")}
            for row in rows
        ]
        found[table] = sorted(_without_sim(kept, sim_id), key=repr)
    return found


class RecordingStore(PostgresSimStore):
    """The real store, with the last step of each save that landed kept in `saves`."""

    def __init__(self, connection):
        super().__init__(connection)
        self.saves: list[int] = []

    def write_steps(self, sim_id, after_step, through_step, *args, **kwargs):
        super().write_steps(sim_id, after_step, through_step, *args, **kwargs)
        self.saves.append(through_step)


class OutcomeSteps(NamedTuple):
    decisions: set[int]  # some decision's outcomes were all known from here
    outcomes: set[int]  # any one outcome was known from here


@dataclass
class ScriptedSim:
    """A sim of the agent, made with `scripted_sim`, and run or carried on with `run`."""

    store: RecordingStore
    market: InMemoryMarket
    script: dict[int, str]
    sim_id: int
    memory_db: object = None  # the memory login's database, for a sim with memory
    cost: float = 0.0  # of each call to Jev, in dollars
    recalled: list[Recall] = field(default_factory=list)

    @property
    def saves(self) -> list[int]:
        """The last step of each save that landed, in order."""
        return self.store.saves

    def run(
        self,
        before=nothing_happens,
        before_selecting=nothing_happens,
        report=lambda line: None,
    ):
        """Run the sim, or carry it on after its last completed step. `before(step)` is called
        as Jev is first asked at a step, `before_selecting(step)` as the LLM is; either may
        raise to stop the sim there."""
        row = self.store.sim(self.sim_id)
        last = row["LAST_COMPLETED_STEP"]
        first = row["FIRST_STEP"] if last is None else last + 1
        memory = {}
        if self.memory_db is not None:
            lookups = Lookups(self.memory_db.memory_store())
            memory = {
                "lookups_at": lambda at: RecallingLookups(lookups, at, self.recalled),
                "selector": ClosestThree(before_selecting),
            }
        return run_sim(
            self.store,
            self.market,
            self.sim_id,
            jev=ScriptedJev(self.script, first, before, self.cost),
            report=report,
            **memory,
        )

    def outcome_steps(self, con) -> OutcomeSteps:
        """When the sim's outcomes became known, read through `con` (the setup login)."""
        decisions = con.execute(
            "SELECT OUTCOMES_KNOWN_FROM FROM MEMORY.DECISIONS "
            "WHERE SIM = %s AND OUTCOMES_KNOWN_FROM IS NOT NULL",
            (self.sim_id,),
        ).fetchall()
        outcomes = con.execute(
            "SELECT KNOWN_FROM FROM MEMORY.OUTCOMES WHERE SIM = %s", (self.sim_id,)
        ).fetchall()
        return OutcomeSteps({s for (s,) in decisions}, {s for (s,) in outcomes})


def price(step: int) -> float:
    return 100.0 + 0.1 * max(0, step - FIRST_STEP)


def made_up_market(asset: str = CRYPTO) -> tuple[InMemoryMarket, MadeUpMemory]:
    """The made-up market with one asset, and the made-up memory holding its snapshots (but no
    episode). Each step's snapshot differs a little from the one before, and shows a hammer."""
    market = make_market((asset,))
    measured = MadeUpMemory(dataset=DATASET)
    bars, snapshots = [], {}
    for flat in market.bars_by_asset[DATASET][asset]:
        step = flat.step
        bars.append(Bar(step, *[price(step)] * 4))
        measured.snapshot(
            asset,
            step,
            features=vector(0.1 * (step % 7), 0.1 * (step % 5)),
            embedding=(1.0, 0.1 * (step % 11), 0.0),
            window=[("hammer", 0)],
            asset_class=str(market.datasets[0].assets[asset]),
        )
        row = measured.store.snapshots[(DATASET, asset, step)]
        snapshots[step] = {
            asset: Snapshot(
                situation_text=row["SITUATION_TEXT"],
                typical_move=0.5,
                bars_left=(-step - _STEPS_AFTER_SESSION) % 96
                if asset == STOCK
                else None,
                patterns=("hammer",),
            )
        }
    in_memory = InMemoryMarket(
        market.datasets, {DATASET: {asset: bars}}, {DATASET: snapshots}, PLAYBOOK
    )
    return in_memory, measured


def write_snapshots(measured: MadeUpMemory, con) -> None:
    """The crypto's snapshots into the tables the memory lookups read, through `con` (the setup
    login)."""
    insert(
        con,
        "REF.ASSETS",
        [{"DATASET": DATASET, "MASKED_ID": CRYPTO, "ASSET_CLASS": "crypto"}],
    )
    insert(
        con,
        "FEATURES.SNAPSHOTS",
        [
            {
                "DATASET": DATASET,
                "ASSET": asset,
                "STEP": step,
                "MEASUREMENTS": s["MEASUREMENTS"],
                "FEATURE_VECTOR": s["FEATURE_VECTOR"],
                "SITUATION_TEXT": s["SITUATION_TEXT"],
                "EMBEDDING": [
                    *s["EMBEDDING"],
                    *[0.0] * (EMBEDDING_SIZE - len(s["EMBEDDING"])),
                ],
            }
            for (_, asset, step), s in measured.store.snapshots.items()
        ],
    )
    insert(con, "FEATURES.PATTERNS", measured.store.patterns)


def scripted_sim(
    connection,
    market: InMemoryMarket,
    script: dict[int, str],
    first_step: int = FIRST_STEP,
    last_step: int = LAST_STEP,
    memory_db=None,
    cost: float = 0.0,
    spending_cap: float | None = None,
) -> ScriptedSim:
    """A new practice sim of the agent, with memory when `memory_db` is given. The checker is
    not asked: it keeps a practice sim of the agent to one day."""
    store = RecordingStore(connection)
    request = SimRequest(
        dataset=DATASET,
        variant="memory_off" if memory_db is None else "memory_on",
        kind="practice",
        first_step=first_step,
        last_step=last_step,
        spending_cap=spending_cap,
    )
    planned = plan_sim(store, market, request, load_spending_settings())
    return ScriptedSim(store, market, script, planned.store_in(store), memory_db, cost)
