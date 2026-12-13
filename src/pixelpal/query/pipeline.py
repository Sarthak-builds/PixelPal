"""The query pipeline (ADR 0014, ADR 0020; architecture.md section 8).

normalize, time, slots, intent (with session inheritance), plan, render. Each stage is a plain
function `state -> partial dict`. After the stages, the answer is stored (its id is the
`provenance_id`), the session row is written, and the query is logged. Run `ask` inside one writer
job: it writes `answers`, `sessions`, and `query_log`.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import sqlcipher3

from pixelpal.config import Settings
from pixelpal.db.sql import load_sql
from pixelpal.perception.embedder import Embedder
from pixelpal.query.answers import store_answer
from pixelpal.query.fact_text import search_facts
from pixelpal.query.intent import IntentConfig, IntentModels, classify
from pixelpal.query.intents_photos import build_runner
from pixelpal.query.log import log_query, run_timed
from pixelpal.query.normalize import normalize
from pixelpal.query.plan import run_intent
from pixelpal.query.render import render
from pixelpal.query.sessions import inherited_intent, record_session
from pixelpal.query.slots import build_gazetteer, extract_slots
from pixelpal.query.temporal import resolve
from pixelpal.query.types import (
    Answer,
    ArmSwitches,
    Chip,
    PlanResult,
    QueryState,
    Slots,
    Stage,
    TimeRange,
)
from pixelpal.times import utc_text

ONE_DAY = timedelta(days=1)
# The intents the owner can pick when the parse is unclear (chips; ADR 0014 "ask only when...").
SUGGESTIONS = (
    ("photos", "find_photos"),
    ("who was with", "who_with"),
    ("where", "where_was_i"),
    ("how many", "count_events"),
)


EPISODE_INTENTS = frozenset(
    {"who_with", "last_seen_person", "count_events", "where_was_i", "timeline", "about_entity"}
)


@dataclass(frozen=True)
class PipelineDeps:
    embedder: Embedder
    settings: Settings
    hmac_key: bytes
    home_tz: ZoneInfo
    intents: IntentModels = field(init=False)  # built on the first non-rule query
    arm: ArmSwitches | None = None  # eval arms only; None is the product behaviour

    def __post_init__(self) -> None:
        object.__setattr__(self, "intents", IntentModels(self.embedder))


@dataclass(frozen=True)
class AskOutcome:
    answer: Answer
    intent: str
    plan: PlanResult
    timings_ms: dict[str, float]


def _has_any_slot(slots: Slots) -> bool:
    return bool(slots.people or slots.places or slots.document_types or slots.time)


def _year_range(year: int, tz: ZoneInfo) -> TimeRange:
    return TimeRange(datetime(year, 1, 1, tzinfo=tz), datetime(year + 1, 1, 1, tzinfo=tz))


def _time_stage(deps: PipelineDeps, year: int | None) -> Stage:
    def stage(state: QueryState) -> dict[str, object]:
        if year is not None:  # the --year option is a hard filter that beats the text
            return {"time": _year_range(year, deps.home_tz)}
        return {"time": resolve(state["text"], state["now"], deps.home_tz)}

    return stage


def _slots_stage(conn: sqlcipher3.Connection) -> Stage:
    def stage(state: QueryState) -> dict[str, object]:
        slots = extract_slots(state["text"], build_gazetteer(conn))
        return {"slots": replace(slots, time=state.get("time"))}

    return stage


def _intent_stage(conn: sqlcipher3.Connection, deps: PipelineDeps, new: bool) -> Stage:
    config = IntentConfig.from_settings(deps.settings)

    def stage(state: QueryState) -> dict[str, object]:
        found = classify(state["text"], deps.embedder, config, deps.intents)
        inherited = inherited_intent(
            conn, state["now"], has_intent=found.source != "fallback", slots=state["slots"], new=new
        )
        source = "inherited" if inherited else found.source
        return {
            "intent": inherited or found.intent,
            "intent_score": found.score,
            "intent_margin": found.margin,
            "intent_source": source,
        }

    return stage


def _effective_intent(intent: str, arm: ArmSwitches | None) -> str:
    """An arm without episodes searches photos instead of running an episode intent."""
    if arm is not None and not arm.episode_intents and intent in EPISODE_INTENTS:
        return "find_photos"
    return intent


def _run_plan(conn: sqlcipher3.Connection, deps: PipelineDeps, state: QueryState) -> PlanResult:
    if state["intent"] == "find_photos":
        keep_filters = deps.arm is None or deps.arm.person_place_filters
        runner = build_runner(
            deps.embedder, deps.settings, state["text"], person_place_filters=keep_filters
        )
        return runner(conn, state["slots"])
    return run_intent(conn, state["intent"], state["slots"])


def _plan_stage(conn: sqlcipher3.Connection, deps: PipelineDeps) -> Stage:
    def stage(state: QueryState) -> dict[str, object]:
        intent = _effective_intent(state["intent"], deps.arm)
        plan = _run_plan(conn, deps, {**state, "intent": intent})
        unclear = state["intent_source"] == "fallback" and not _has_any_slot(state["slots"])
        if not unclear or plan.rows:
            return {"plan": plan, "intent": intent}
        hits = search_facts(conn, deps.embedder, state["text"])  # before out_of_scope (ADR 0014)
        if not hits:
            return {"plan": PlanResult(), "intent": "out_of_scope"}
        rows = [{"text": h.text} for h in hits]
        return {
            "plan": PlanResult(rows=rows, fact_ids=tuple(h.fact_id for h in hits)),
            "intent": "fact_search",
        }

    return stage


def _day_hint(conn: sqlcipher3.Connection, time: TimeRange | None) -> tuple[str, Chip] | None:
    """An empty single day: say when the day before or after has photos (spec 07, ask rule 3)."""
    if time is None or time.end - time.start != ONE_DAY:
        return None
    for label, start in (("the day before", time.start - ONE_DAY), ("the day after", time.end)):
        end = start + ONE_DAY
        found = conn.execute(
            load_sql("internal/count_photos_between.sql"),
            {"start": utc_text(start), "end": utc_text(end)},
        ).fetchone()[0]
        if found:
            note = f"There are no photos on that day, but there are {found} on {label}."
            return note, Chip("time", label, "time")
    return None


def _ask_more(conn: sqlcipher3.Connection, state: QueryState, answer: Answer) -> Answer:
    """Ask only in three cases: close fuzzy names (the renderer does it), an unclear intent with
    nothing found, and an empty weekday whose neighbour has photos. Never when results exist."""
    plan = state["plan"]
    if plan.rows or state["intent"] == "out_of_scope":
        return answer
    hint = _day_hint(conn, state["slots"].time)
    if hint is not None:
        return replace(answer, text=f"{answer.text}\n{hint[0]}", chips=(*answer.chips, hint[1]))
    if state["intent_source"] == "fallback":
        chips = tuple(Chip("intent", label, name) for label, name in SUGGESTIONS)
        text = f"{answer.text}\nI am not sure what you want to know. Do you want one of these?"
        return replace(answer, text=text, chips=(*answer.chips, *chips))
    return answer


def _render_stage(conn: sqlcipher3.Connection) -> Stage:
    def stage(state: QueryState) -> dict[str, object]:
        plan, intent = state["plan"], state["intent"]
        provenance_id = store_answer(conn, state["now"], intent, plan)
        answer = render(intent, plan, state["slots"], provenance_id=provenance_id)
        return {"answer": _ask_more(conn, state, answer)}

    return stage


def _parse_stages(
    conn: sqlcipher3.Connection, deps: PipelineDeps, new: bool, year: int | None
) -> list[tuple[str, Stage]]:
    """The read-only stages: normalize, time, slots, intent."""
    return [
        ("normalize", lambda s: {"text": normalize(s["raw"])}),
        ("time", _time_stage(deps, year)),
        ("slots", _slots_stage(conn)),
        ("intent", _intent_stage(conn, deps, new)),
    ]


def parse_query(
    conn: sqlcipher3.Connection,
    deps: PipelineDeps,
    raw: str,
    *,
    now: datetime,
    new: bool = True,
    year: int | None = None,
) -> QueryState:
    """Parse a query without running its SQL or writing anything (used by the golden plans)."""
    start: QueryState = {"raw": raw, "now": now, "home_tz": deps.home_tz}
    return run_timed(start, _parse_stages(conn, deps, new, year))[0]


def ask(
    conn: sqlcipher3.Connection,
    deps: PipelineDeps,
    raw: str,
    *,
    now: datetime,
    new: bool = False,
    year: int | None = None,
) -> AskOutcome:
    """Answer one query. `new` ignores the last session; `year` is a hard time filter."""
    stages = [
        *_parse_stages(conn, deps, new, year),
        ("plan", _plan_stage(conn, deps)),
        ("render", _render_stage(conn)),
    ]
    start: QueryState = {"raw": raw, "now": now, "home_tz": deps.home_tz}
    state, timings = run_timed(start, stages)
    plan, intent, slots = state["plan"], state["intent"], state["slots"]
    record_session(conn, now, intent, slots, list(plan.photo_ids))
    log_query(conn, now, deps.hmac_key, state["text"], intent, slots, timings, len(plan.rows))
    return AskOutcome(state["answer"], intent, plan, timings)
