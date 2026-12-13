"""The `pp` command line. No business logic here: commands call into the library."""

import asyncio
import importlib
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, NoReturn, Protocol
from zoneinfo import ZoneInfo

import typer

from pixelpal.config import Settings
from pixelpal.db.backup import backup_database, list_backups
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.db.init import AlreadyInitialisedError, init_database
from pixelpal.db.reference import read_reference_records
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.doctor import DiskFree, exit_code, format_report, run_doctor
from pixelpal.ingest.jobs import (
    DOCS_MODEL_ID,
    EMBED_MODEL_ID,
    FACES_MODEL_ID,
    OCR_MODEL_ID,
    PLACES_MODEL_ID,
    STAGE_DOCS,
    STAGE_EMBED_IMG,
    STAGE_EMBED_TXT,
    STAGE_FACES,
    STAGE_OCR,
    STAGE_PLACES,
    count_ready,
)
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import (
    DocStage,
    EmbedImgStage,
    EmbedTxtStage,
    ExifStage,
    FaceStage,
    OcrStage,
    PlaceStage,
    ThumbStage,
)
from pixelpal.ingest.workers import Stage, StageReport, run_stage
from pixelpal.logs import configure_logging
from pixelpal.memory.consolidate import (
    ConsolidateParams,
    ConsolidateReport,
    consolidate,
    tables_exist,
)
from pixelpal.memory.documents import get_document, list_documents
from pixelpal.memory.episodes import SegmenterConfig
from pixelpal.memory.faces_assign import AssignParams
from pixelpal.memory.facts import current_facts
from pixelpal.memory.forget import (
    compact,
)
from pixelpal.memory.forget_target import forget_target
from pixelpal.memory.home import HomeConfig
from pixelpal.memory.people import (
    InputError,
    correct,
    list_people,
)
from pixelpal.memory.place_views import list_episodes, list_places, place_coverage
from pixelpal.memory.places_fuse import PlaceScoringConfig
from pixelpal.memory.provenance import explain, render_tree
from pixelpal.memory.reveal import reveal_document
from pixelpal.memory.review import answer_item, card, open_items
from pixelpal.memory.trips import TripConfig
from pixelpal.perception.embedder import Embedder, SentenceEmbedder
from pixelpal.perception.faces import FaceEngine, FaceParams, OpenCvFaceEngine
from pixelpal.perception.id_docs import DocParams
from pixelpal.perception.ocr import OcrEngine, RapidOcrEngine
from pixelpal.perception.places import ReferenceData
from pixelpal.query.fact_text import embed_fact_texts, pending_fact_texts
from pixelpal.query.pipeline import AskOutcome, PipelineDeps
from pixelpal.query.pipeline import ask as pipeline_ask
from pixelpal.security.keys import (
    KEYRING_HMAC_USER,
    InvalidRecoveryCodeError,
    KeyringStore,
    KeyStore,
    get_or_create_hmac_key,
    key_from_recovery_code,
)
from pixelpal.security.pin import (
    PinMismatchError,
    PinParams,
    PinResult,
    PinTooShortError,
    check_new_pin,
    pin_is_set,
    set_pin,
    verify_pin,
)
from pixelpal.times import utc_text


class EvalOutcome(Protocol):
    """What `pp eval` needs from a tier run. The eval code stays outside `src` (typed here)."""

    report: str
    passed: bool
    gates: Any


class TierRunner(Protocol):
    def __call__(self, tier: int, *, seed: int, out_dir: Path | None) -> EvalOutcome: ...


Opener = Callable[[Path], None]
HASH_PREFIX_LENGTH = 12  # a photo id is shown as the first 12 characters of its content_hash
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Factories:
    """Builders for the heavy parts. Called only when a command needs them (tests pass fakes)."""

    text_embedder: Callable[[], Embedder]  # CPU: queries and OCR text
    image_embedder: Callable[[], Embedder]  # GPU: images
    face_engine: Callable[[], FaceEngine]
    ocr_engine: Callable[[], OcrEngine]
    hmac_store: Callable[[], KeyStore]


def _real_factories() -> Factories:
    return Factories(
        text_embedder=lambda: SentenceEmbedder(Settings(), Settings().embedder_text_device),
        image_embedder=lambda: SentenceEmbedder(Settings(), Settings().embedder_device),
        face_engine=lambda: OpenCvFaceEngine(Settings()),
        ocr_engine=lambda: RapidOcrEngine(Settings()),
        hmac_store=lambda: KeyringStore(user=KEYRING_HMAC_USER),
    )


def _consolidate_params(settings: Settings) -> ConsolidateParams:
    return ConsolidateParams(
        assign=AssignParams.from_settings(settings),
        merge_dist=1.0 - settings.faces_merge_cosine_min,
        segment=SegmenterConfig.from_settings(settings),
        home=HomeConfig(home_tz=settings.home_tz),
        trip=TripConfig.from_settings(settings),
    )


def _consolidate_line(report: ConsolidateReport) -> str:
    # Counts only: persons, faces and paths are private (ADR 0010).
    return (
        f"Consolidate done: {report.assigned} faces assigned, {report.deferred} deferred, "
        f"{report.merges_proposed} merges proposed, {report.low_margin_queued} low-margin "
        f"queued, {report.self_proposed} self proposed, {report.episodes} episodes, "
        f"{report.trips} trips, {report.facts} facts."
    )


def _consolidate_or_refuse(
    writer: Writer, params: ConsolidateParams, prefix: str
) -> ConsolidateReport:
    """Run the pass. A failed step gives exit code 1 and its name; the error text stays private."""
    try:
        return consolidate(writer, params)
    except Exception as error:  # noqa: BLE001 - one clear line instead of a traceback
        step = next((n for n in getattr(error, "__notes__", []) if "step failed" in n), "")
        _refuse(f"{step or 'a step failed'}. Earlier steps are kept; run it again.", prefix)


def _refuse(message: str, prefix: str = "Not changed") -> NoReturn:
    typer.echo(f"{prefix}: {message}", err=True)
    raise typer.Exit(code=1)


def _open_writer(store_factory: Callable[[], KeyStore], prefix: str) -> Writer:
    """Open the writer with the keyring key, or stop with a clear error and exit code 1."""
    settings = Settings()
    key = store_factory().get_key()
    if key is None or not settings.db_path.exists():
        _refuse("no key in the key store, or no database. Run `pp init` first.", prefix)
    try:
        return Writer(settings.db_path, key)
    except (WrongKeyError, InvalidKeyError):
        _refuse("the stored key does not open the database.", prefix)


def _ask_choice() -> str:
    """Ask until the owner gives y, n, s (skip, item stays open) or q (stop)."""
    while True:
        choice = str(typer.prompt("yes / no / skip / quit [y/n/s/q]")).strip().lower()[:1]
        if choice in ("y", "n", "s", "q"):
            return choice


def _build[T](factory: Callable[[], T], extra: str, prefix: str = "Index failed") -> T:
    """Build a heavy part. A missing optional extra gives a clear error, not a traceback."""
    try:
        return factory()
    except ModuleNotFoundError:
        _refuse(f"the optional extra is not installed. Run `uv sync --extra {extra}`.", prefix)


def _embed_fact_texts(writer: Writer, factories: Factories) -> int:
    """Embed the fact texts that changed. The model is built only when some text changed."""
    now = datetime.now(UTC)
    pending = writer.submit(lambda conn: pending_fact_texts(conn, now)).result()
    if not pending:
        return 0
    embedder = _build(factories.text_embedder, "embed")
    return writer.submit(lambda conn: embed_fact_texts(conn, embedder, now)).result()


async def _run_if_pending[R](
    writer: Writer,
    name: str,
    model_id: str,
    make_stage: Callable[[], Stage[R]],
    now: Callable[[], datetime],
) -> StageReport:
    """Run a stage only when it has jobs that can run now, so its model is built only then."""
    count = await asyncio.wrap_future(writer.submit(lambda conn: count_ready(conn, name, model_id)))
    if count == 0:
        return StageReport()
    return await run_stage(writer, make_stage(), now)


def _load_reference(path: Path) -> ReferenceData:
    records = read_reference_records(path)
    return ReferenceData.from_records(records.pois, records.localities)


async def _run_places(
    writer: Writer, settings: Settings, now: Callable[[], datetime]
) -> StageReport:
    """Run `places` only when the reference file exists. With none, its jobs stay pending."""
    path = settings.places_reference_path
    if path is None or not path.is_file():
        # Setting name only: the path is not logged.
        logger.info(
            "places stage skipped: reference file missing",
            extra={"stage": STAGE_PLACES, "reason": "places_reference_path"},
        )
        return StageReport()
    return await _run_if_pending(
        writer,
        STAGE_PLACES,
        PLACES_MODEL_ID,
        lambda: PlaceStage(
            reference=_load_reference(path),
            settings=settings,
            config=PlaceScoringConfig.from_settings(settings),
        ),
        now,
    )


async def _run_all_stages(writer: Writer, settings: Settings, factories: Factories) -> StageReport:
    """Stage order: exif, thumb, embed_img, faces, ocr, docs, places, embed_txt. One at a time."""
    now = lambda: datetime.now(UTC)  # noqa: E731 - one clock for all stages

    def embed_img() -> EmbedImgStage:
        return EmbedImgStage(embedder=_build(factories.image_embedder, "embed"))

    def faces() -> FaceStage:
        engine = _build(factories.face_engine, "faces")
        params = FaceParams.from_settings(settings)
        return FaceStage(
            detector=engine,
            embedder=engine,
            params=params,
            now=now,
            hmac_key=lambda: get_or_create_hmac_key(factories.hmac_store()),
        )

    def ocr() -> OcrStage:
        hmac_key = get_or_create_hmac_key(factories.hmac_store())
        engine = _build(factories.ocr_engine, "ocr")
        return OcrStage(engine=engine, hmac_key=hmac_key, min_boxes=settings.ocr_min_boxes, now=now)

    def docs() -> DocStage:
        return DocStage(
            embedder=_build(factories.text_embedder, "embed"),
            prompt=settings.docs_prototype_prompt,
            params=DocParams.from_settings(settings),
            now=now,
            blur_radius=settings.thumb_blur_radius,
            hmac_key=lambda: get_or_create_hmac_key(factories.hmac_store()),
        )

    def embed_txt() -> EmbedTxtStage:
        return EmbedTxtStage(embedder=_build(factories.text_embedder, "embed"))

    reports = [
        await run_stage(writer, ExifStage(home_tz=settings.home_tz), now),
        await run_stage(writer, ThumbStage(now=now, blur_radius=settings.thumb_blur_radius), now),
        await _run_if_pending(writer, STAGE_EMBED_IMG, EMBED_MODEL_ID, embed_img, now),
        await _run_if_pending(writer, STAGE_FACES, FACES_MODEL_ID, faces, now),
        await _run_if_pending(writer, STAGE_OCR, OCR_MODEL_ID, ocr, now),
        await _run_if_pending(writer, STAGE_DOCS, DOCS_MODEL_ID, docs, now),
        await _run_places(writer, settings, now),
        await _run_if_pending(writer, STAGE_EMBED_TXT, EMBED_MODEL_ID, embed_txt, now),
    ]
    return StageReport(
        done=sum(r.done for r in reports),
        retry_later=sum(r.retry_later for r in reports),
        gave_up=sum(r.gave_up for r in reports),
        no_file=sum(r.no_file for r in reports),
    )


def _register_init_doctor(
    app: typer.Typer, store_factory: Callable[[], KeyStore], disk_free: DiskFree | None
) -> None:
    @app.command()
    def init() -> None:
        """Create the encrypted database and show the recovery code once."""
        settings = Settings()
        try:
            code = init_database(settings.db_path, SQL_DIR / "schema", store_factory())
        except AlreadyInitialisedError as error:
            _refuse(str(error))
        typer.echo("Database created. Write down this recovery code. It is shown only once:")
        typer.echo(code)

    @app.command()
    def doctor() -> None:
        """Check that this machine can run PixelPal."""
        settings, store = Settings(), store_factory()
        results = (
            run_doctor(settings, store)
            if disk_free is None
            else run_doctor(settings, store, disk_free=disk_free)
        )
        typer.echo(format_report(results))
        raise typer.Exit(code=exit_code(results))


def _register_backup_recover(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command()
    def backup() -> None:
        """Save an encrypted snapshot of the database. The last 3 are kept."""
        db_path = Settings().db_path
        key = store_factory().get_key()
        if key is None or not db_path.exists():
            _refuse("no key in the key store, or no database.", "Backup failed")
        try:
            saved = backup_database(db_path, key)
        except WrongKeyError:
            _refuse("the stored key does not open the database.", "Backup failed")
        except InvalidKeyError:
            _refuse("the stored key is not valid.", "Backup failed")
        typer.echo(f"Backup saved: {saved}")

    @app.command()
    def recover() -> None:
        """Put the key back in the key store from the recovery code."""
        db_path = Settings().db_path
        if not db_path.exists():
            _refuse("there is no database to recover. Run `pp init` first.")
        code = typer.prompt("Recovery code", hide_input=True)
        try:
            key = key_from_recovery_code(code)
            open_encrypted(db_path, key).close()
        except InvalidRecoveryCodeError:
            _refuse("the recovery code is not valid.")
        except WrongKeyError:
            _refuse("this code does not open the database.")
        store_factory().set_key(key)
        typer.echo("Key restored.")


def _register_forget(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    @app.command()
    def forget(
        kind: Annotated[str, typer.Argument(help="photo, person, or document")],
        target: Annotated[str, typer.Argument(help="photo id (or prefix), person id, document id")],
        yes: Annotated[bool, typer.Option("--yes", help="Do not ask first.")] = False,
    ) -> None:
        """Delete a photo, a person, or a document for good. Nothing can bring it back."""
        if kind not in ("photo", "person", "document"):
            _refuse("say photo, person, or document.", "Forget failed")
        if not yes:
            typer.confirm(f"Forget this {kind} for good?", abort=True)
        key = get_or_create_hmac_key(factories.hmac_store())
        with _open_writer(store_factory, "Forget failed") as writer:
            try:
                writer.submit(
                    lambda conn: forget_target(
                        conn, kind, target, now=datetime.now(UTC), hmac_key=key
                    )
                ).result()
            except InputError as error:
                _refuse(str(error), "Forget failed")
            compact(writer)
        typer.echo(f"Forgotten: one {kind}. Run `pp consolidate` to rebuild what depended on it.")
        _warn_about_backups()


def _warn_about_backups() -> None:
    old = list_backups(Settings().db_path)
    if old:
        names = ", ".join(p.name for p in old)
        typer.echo(
            f"Warning: {len(old)} backup(s) may still hold it: {names}. "
            "They go when newer backups push them out (the last 3 are kept)."
        )


def _register_facts(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command()
    def facts(
        limit: int = typer.Option(50, min=1, help="Show at most this many facts."),
    ) -> None:
        """List current facts: ids, predicate, tier, support. No values."""
        settings = Settings()
        key = store_factory().get_key()
        if key is None or not settings.db_path.exists():
            _refuse("no key in the key store, or no database. Run `pp init` first.", "Facts failed")
        try:
            conn = open_encrypted(settings.db_path, key)
        except (WrongKeyError, InvalidKeyError):
            _refuse("the stored key does not open the database.", "Facts failed")
        try:
            current = current_facts(conn, at=datetime.now(UTC))
        finally:
            conn.close()
        typer.echo(f"Facts: {len(current)} current.")
        for fact in current[:limit]:
            typer.echo(
                f"{fact.id}  {fact.predicate}  {fact.subject} {fact.object}  "
                f"{fact.trust_tier}  support {fact.support_count}"
            )


def _register_scan(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    @app.command()
    def scan() -> None:
        """Look for new, moved and missing photos in your source folders."""
        settings = Settings()
        if not settings.source_folders:
            _refuse("no source folders. Set PP_SOURCE_FOLDERS.", "Scan failed")
        with _open_writer(store_factory, "Scan failed") as writer:
            report = scan_folders(
                settings.source_folders,
                writer,
                datetime.now(UTC),
                hmac_key=lambda: get_or_create_hmac_key(factories.hmac_store()),
            )
        # Counts only: paths and file names are private and never printed (ADR 0010).
        typer.echo(
            f"Scan done: {report.new_photos} new photos, {report.jobs_created} jobs added, "
            f"{report.edited} edited, {report.forgotten} forgotten, {report.moved} moved, "
            f"{report.missing} missing, "
            f"{report.waiting} waiting, {report.unreadable} unreadable, "
            f"{report.folders_not_found} folders not found."
        )


def _register_index(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    @app.command()
    def index() -> None:
        """Run the pending jobs (photo time) and stop when none are left."""
        settings = Settings()
        writer = _open_writer(store_factory, "Index failed")
        configure_logging()
        with writer:
            report = asyncio.run(_run_all_stages(writer, settings, factories))
            people = (
                _consolidate_or_refuse(writer, _consolidate_params(settings), "Index failed")
                if writer.submit(tables_exist).result()
                else None
            )
            embedded = _embed_fact_texts(writer, factories)
        typer.echo(
            f"Index done: {report.done} done, {report.retry_later} to retry, "
            f"{report.gave_up} gave up, {report.no_file} waiting for input, "
            f"{embedded} fact texts embedded."
        )
        if people is not None:
            typer.echo(_consolidate_line(people))

    @app.command("consolidate")
    def consolidate_command() -> None:
        """Assign faces, refresh exemplars, and queue merge, low-margin and self items."""
        settings = Settings()
        writer = _open_writer(store_factory, "Consolidate failed")
        configure_logging()
        with writer:
            report = _consolidate_or_refuse(
                writer, _consolidate_params(settings), "Consolidate failed"
            )
        typer.echo(_consolidate_line(report))


def _print_answer(outcome: AskOutcome, limit: int) -> None:
    """Text, photo lines, chips, and the source id. Ids and counts only: no path, no OCR text."""
    typer.echo(outcome.answer.text)
    rows = {r["content_hash"]: r for r in outcome.plan.rows if "content_hash" in r}
    for content_hash in outcome.answer.photo_ids[:limit]:
        row = rows.get(content_hash)
        extra = f"  {row['score']:.4f}  {row['hits']}" if row is not None else ""
        typer.echo(f"{content_hash[:HASH_PREFIX_LENGTH]}{extra}")
    if outcome.answer.chips:
        typer.echo("Chips: " + ", ".join(f"[{c.kind}: {c.label}]" for c in outcome.answer.chips))
    if outcome.answer.provenance_id is not None:
        typer.echo(f"Sources: pp explain answer {outcome.answer.provenance_id}")


def _register_ask(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    @app.command()
    def ask(
        query: str = typer.Argument(..., help="Your question, in English or Hinglish."),
        year: int | None = typer.Option(None, help="Keep only photos taken in this year."),
        limit: int | None = typer.Option(None, min=1, help="Show at most this many photos."),
        new: bool = typer.Option(False, "--new", help="Ignore your last question."),
    ) -> None:
        """Answer a question about your photos. Prints the answer, photo ids, chips, and sources."""
        settings = Settings()
        if limit is not None:
            settings = settings.model_copy(update={"search_limit": limit})
        key = get_or_create_hmac_key(factories.hmac_store())
        now = datetime.now(UTC)
        with _open_writer(store_factory, "Ask failed") as writer:
            deps = PipelineDeps(
                embedder=_build(factories.text_embedder, "embed", "Ask failed"),
                settings=settings,
                hmac_key=key,
                home_tz=ZoneInfo(settings.home_tz),
            )
            outcome = writer.submit(
                lambda conn: pipeline_ask(conn, deps, query, now=now, new=new, year=year)
            ).result()
        _print_answer(outcome, limit or settings.search_limit)


def _register_people_review(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command()
    def people(
        all_: bool = typer.Option(False, "--all", help="Include hidden persons."),
    ) -> None:
        """List persons: id, name, face count, self marker, alias count. Counts only."""
        with _open_writer(store_factory, "People failed") as writer:
            rows = writer.submit(lambda c: list_people(c, include_hidden=all_)).result()
        for p in rows:
            typer.echo(
                f"{p.id}  {p.display_name or 'unnamed'}  "
                f"{'visible' if p.visible else 'hidden'}  faces={p.faces}  "
                f"aliases={p.aliases}" + ("  self" if p.is_self else "")
            )

    @app.command()
    def review(limit: int | None = typer.Option(None, min=1, help="Ask at most N items.")) -> None:
        """Answer open review items one by one, oldest first. Nothing applies without an answer."""
        with _open_writer(store_factory, "Review failed") as writer:
            items = writer.submit(lambda c: open_items(c, limit)).result()
            if not items:
                typer.echo("No open items.")
            for item in items:
                typer.echo(card(item))
                choice = _ask_choice()
                if choice == "q":
                    break
                if choice != "s":
                    answer_item(writer, item, yes=choice == "y")


def _register_correct(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    correct_app = typer.Typer(no_args_is_help=True, help="Change people and places directly.")
    app.add_typer(correct_app, name="correct")

    def run_correction(op: str, **args: object) -> None:
        with _open_writer(store_factory, "Correction failed") as writer:
            try:
                correct(writer, op, relations=Settings().state_relations, **args)
            except InputError as error:
                _refuse(str(error), "Correction failed")
        typer.echo("Correction saved.")

    @correct_app.command("rename")
    def correct_rename(person: int, name: str) -> None:
        """Set the display name of a person."""
        run_correction("rename", person_id=person, display_name=name)

    @correct_app.command("add-alias")
    def correct_add_alias(person: int, alias: str) -> None:
        """Add an alias to a person."""
        run_correction("add_alias", person_id=person, alias=alias)

    @correct_app.command("merge")
    def correct_merge(source: int, target: int) -> None:
        """Merge the source person into the target. The source stays as a tombstone."""
        run_correction("merge_person", source=source, target=target)

    @correct_app.command("split")
    def correct_split(
        faces: Annotated[list[str], typer.Argument(help="<photo id>:<face number>")],
    ) -> None:
        """Move the faces to a new person."""
        run_correction("split_person", faces=faces)

    @correct_app.command("assign")
    def correct_assign(face: str, person: int) -> None:
        """Say that a face belongs to a person."""
        run_correction("assign_face", face=face, person_id=person)

    @correct_app.command("not-this-person")
    def correct_not_this_person(face: str, person: int) -> None:
        """Say that a face does not belong to a person."""
        run_correction("not_this_person", face=face, person_id=person)

    @correct_app.command("set-place")
    def correct_set_place(photo: str, name: str) -> None:
        """Set the place of one photo (a POI key, a place name, or a new name)."""
        run_correction("set_place", content_hash=photo, name=name)

    @correct_app.command("rename-place")
    def correct_rename_place(place: int, name: str) -> None:
        """Give a place a new name. Its id stays."""
        run_correction("rename_place", place_id=place, name=name)

    @correct_app.command("confirm-fact")
    def correct_confirm_fact(fact: int) -> None:
        """Say that a fact is true. This lifts an earlier rejection."""
        run_correction("confirm_fact", fact_id=fact)

    @correct_app.command("reject-fact")
    def correct_reject_fact(fact: int) -> None:
        """Say that a fact is false. It is not derived again."""
        run_correction("reject_fact", fact_id=fact)

    @correct_app.command("retract-fact")
    def correct_retract_fact(fact: int) -> None:
        """End a fact you stated, as of now. A derived fact needs reject-fact."""
        run_correction("retract_fact", fact_id=fact, at=utc_text(datetime.now(UTC)))

    @correct_app.command("state")
    def correct_state(
        predicate: str,
        person: int,
        relation: str,
        since: Annotated[
            datetime | None, typer.Option(formats=["%Y-%m-%d"], help="Start date, default now.")
        ] = None,
    ) -> None:
        """State a fact yourself, for example: state relation_to_self 3 mother."""
        start = since.replace(tzinfo=UTC) if since else datetime.now(UTC)
        run_correction(
            "state_fact",
            predicate=predicate,
            person_id=person,
            relation=relation,
            valid_from=utc_text(start),
        )

    @correct_app.command("confirm-self")
    def correct_confirm_self(person: int) -> None:
        """Say that this person is you."""
        run_correction("confirm_self", person_id=person)


def _pin_refusal(result: PinResult) -> str:
    if result.locked_until is not None:
        return f"the PIN is locked until {result.locked_until:%H:%M} UTC."
    return f"wrong PIN. {result.remaining} tries left before a lock."


def _register_pin(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    pin_app = typer.Typer(no_args_is_help=True, help="The PIN that guards reveals.")
    app.add_typer(pin_app, name="pin")

    @pin_app.command("set")
    def pin_set() -> None:
        """Set the PIN, or change it. Asks for the old PIN when one exists."""
        params = PinParams.from_settings(Settings())
        hmac_key = get_or_create_hmac_key(factories.hmac_store())
        now = datetime.now(UTC)
        with _open_writer(store_factory, "PIN not changed") as writer:
            if writer.submit(pin_is_set).result():
                old = str(typer.prompt("Current PIN", hide_input=True))
                check = writer.submit(
                    lambda c: verify_pin(c, old, now, params=params, hmac_key=hmac_key)
                ).result()
                if not check.ok:
                    _refuse(_pin_refusal(check), "PIN not changed")
            new = str(typer.prompt("New PIN", hide_input=True))
            again = str(typer.prompt("New PIN again", hide_input=True))
            try:
                check_new_pin(new, again, params)
            except (PinTooShortError, PinMismatchError) as error:
                _refuse(str(error), "PIN not changed")
            writer.submit(lambda c: set_pin(c, new, now, params=params, hmac_key=hmac_key)).result()
        typer.echo("PIN saved.")


class UnsupportedPlatformError(OSError):
    """The action needs a platform feature this OS does not have."""


def _default_opener(path: Path) -> None:
    if sys.platform != "win32":  # `os.startfile` exists on Windows only
        raise UnsupportedPlatformError("opening the original is supported on Windows only.")
    os.startfile(path)  # opens the file with its default app


def _register_places_episodes(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command()
    def places(
        limit: int | None = typer.Option(None, min=1, help="Show at most N places."),
    ) -> None:
        """List places: id, name, kind, episode count, photo count. Never a coordinate."""
        with _open_writer(store_factory, "Places failed") as writer:
            rows = writer.submit(lambda c: list_places(c, limit)).result()
            cover = writer.submit(place_coverage).result()
        for p in rows:
            typer.echo(f"{p.id}  {p.name}  {p.kind}  episodes={p.episodes}  photos={p.photos}")
        typer.echo(
            f"locality_only_photos={cover.locality_only_photos}  "
            f"no_place_photos={cover.no_place_photos}"
        )

    @app.command()
    def episodes(
        limit: int | None = typer.Option(None, min=1, help="Show at most N episodes."),
    ) -> None:
        """List episodes, newest first: id, UTC times, photos, place, people. No coordinates."""
        with _open_writer(store_factory, "Episodes failed") as writer:
            rows = writer.submit(lambda c: list_episodes(c, limit)).result()
        if not rows:
            typer.echo("No episodes.")
        for e in rows:
            typer.echo(
                f"{e.id}  start_utc={e.start_utc}  end_utc={e.end_utc}  photos={e.photos}  "
                f"place={e.place or '-'}  people={e.people}"
            )


def _register_explain(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command("explain")
    def explain_command(kind: str, id_: Annotated[str, typer.Argument(metavar="ID")]) -> None:
        """Show where a derived row came from, down to photo ids. Ids and counts only."""
        with _open_writer(store_factory, "Explain failed") as writer:
            tree = writer.submit(lambda c: explain(c, kind, id_)).result()
        if tree.root.gap:
            _refuse(
                f"unknown answer {id_}." if kind == "answer" else f"no lineage for {kind} {id_}.",
                "Explain failed",
            )
        for line in render_tree(tree, id_width=HASH_PREFIX_LENGTH):
            typer.echo(line)


def _register_docs(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories, opener: Opener
) -> None:
    @app.command()
    def docs() -> None:
        """List documents: id, type, masked number, photo count. Never a path or raw text."""
        with _open_writer(store_factory, "Docs failed") as writer:
            rows = writer.submit(list_documents).result()
        if not rows:
            typer.echo("No documents.")
        for d in rows:
            typer.echo(f"{d.id}  {d.doc_type}  {d.masked_number}  photos={d.photos}")

    doc_app = typer.Typer(no_args_is_help=True, help="Show or reveal one document.")
    app.add_typer(doc_app, name="doc")

    @doc_app.command("show")
    def doc_show(document: int) -> None:
        """Show type, masked number, photo count and the masked OCR text of the photos."""
        with _open_writer(store_factory, "Show failed") as writer:
            detail = writer.submit(lambda c: get_document(c, document)).result()
        if detail is None:
            _refuse(f"no document {document}.", "Show failed")
        s = detail.summary
        typer.echo(f"{s.id}  {s.doc_type}  {s.masked_number}  photos={s.photos}")
        for content_hash, text in detail.texts:
            typer.echo(f"photo {content_hash[:HASH_PREFIX_LENGTH]}: {text or '(no text)'}")

    @doc_app.command("reveal")
    def doc_reveal(document: int) -> None:
        """Ask for the PIN, then open the original file. Prints no path. Every try is audited."""
        params = PinParams.from_settings(Settings())
        hmac_key = get_or_create_hmac_key(factories.hmac_store())
        now = datetime.now(UTC)
        with _open_writer(store_factory, "Reveal failed") as writer:
            if writer.submit(lambda c: get_document(c, document)).result() is None:
                _refuse(f"no document {document}.", "Reveal failed")
            if not writer.submit(pin_is_set).result():
                _refuse("no PIN is set. Run `pp pin set` first.", "Reveal failed")
            pin = str(typer.prompt("PIN", hide_input=True))
            outcome = writer.submit(
                lambda c: reveal_document(c, document, pin, now, params=params, hmac_key=hmac_key)
            ).result()
        if outcome.status == "refused":
            _refuse(_pin_refusal(outcome.pin), "Reveal refused")
        if outcome.path is None:
            _refuse("the original file is not present on disk.", "Reveal failed")
        try:
            opener(outcome.path)
        except UnsupportedPlatformError as error:
            _refuse(str(error), "Reveal failed")
        except OSError:  # the message may hold the path: do not print it
            _refuse("the file could not be opened.", "Reveal failed")
        typer.echo(f"Opened the original of document {document}.")


def _register_serve(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    @app.command()
    def serve() -> None:
        """Start the local web UI and open the browser (one-time token in the URL)."""
        from pixelpal.api.launch import PortBusyError
        from pixelpal.api.launch import serve as run_server
        from pixelpal.api.state import AppState

        settings = Settings()
        hmac_key = get_or_create_hmac_key(factories.hmac_store())
        configure_logging()
        with _open_writer(store_factory, "Serve failed") as writer:
            state = AppState(
                settings=settings,
                writer=writer,
                hmac_key=hmac_key,
                embedder_factory=factories.text_embedder,
                clock=lambda: datetime.now(UTC),
            )
            try:
                run_server(state)
            except PortBusyError as error:
                _refuse(str(error), "Serve failed")


def _register_launcher(
    app: typer.Typer, store_factory: Callable[[], KeyStore], factories: Factories
) -> None:
    @app.command()
    def launcher() -> None:
        """Start the floating launcher: a global hotkey opens a small search window."""
        from pixelpal.api.launch import PortBusyError
        from pixelpal.api.state import AppState
        from pixelpal.launcher.app import HotkeyConflictError
        from pixelpal.launcher.hotkey import HotkeyError
        from pixelpal.launcher.run import run_launcher

        hmac_key = get_or_create_hmac_key(factories.hmac_store())
        configure_logging()
        with _open_writer(store_factory, "Launcher failed") as writer:
            state = AppState(
                settings=Settings(),
                writer=writer,
                hmac_key=hmac_key,
                embedder_factory=factories.text_embedder,
                clock=lambda: datetime.now(UTC),
            )
            try:
                run_launcher(state)
            except ModuleNotFoundError:
                _refuse(
                    "the optional extra is not installed. Run `uv sync --extra launcher`.",
                    "Launcher failed",
                )
            except (PortBusyError, HotkeyConflictError, HotkeyError) as error:
                _refuse(str(error), "Launcher failed")


def _load_eval(tier_runner: TierRunner | None) -> tuple[TierRunner, Callable[[Any], str]]:
    """Load the eval code when the command runs, so `pp` starts fast.

    `eval/` sits beside `src/` (like `sql/`), so it is found from the repo root, not from a wheel.
    """
    root = Path(__file__).resolve().parents[2]
    if (root / "eval").is_dir() and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        gates = importlib.import_module("eval.gates")
        tiers = importlib.import_module("eval.tiers")
    except ModuleNotFoundError:
        _refuse(
            "run this from the repo checkout (the eval code is not in the package).", "Eval failed"
        )
    return tier_runner or tiers.run_tier, gates.format_gates


def _register_eval(app: typer.Typer, tier_runner: TierRunner | None) -> None:
    @app.command("eval")
    def eval_command(
        tier: Annotated[int, typer.Option(help="2 = CI smoke, 3 = owner, full.")],
        seed: Annotated[int, typer.Option(help="Synthetic world seed.")] = 1,
        out: Annotated[Path | None, typer.Option(help="Directory for the report file.")] = None,
    ) -> None:
        """Run an evaluation tier on synthetic data and check the gates."""
        if tier == 4:
            typer.echo("tier 4 is owner-only and not built")
            raise typer.Exit(code=2)
        if tier not in (2, 3):
            typer.echo(f"unknown tier {tier}; use 2 or 3")
            raise typer.Exit(code=2)
        runner, format_gates = _load_eval(tier_runner)
        result = runner(tier, seed=seed, out_dir=out)
        typer.echo(result.report)
        typer.echo(format_gates(result.gates))
        raise typer.Exit(code=0 if result.passed else 1)


def make_app(
    store_factory: Callable[[], KeyStore],
    *,
    text_embedder_factory: Callable[[], Embedder] | None = None,
    image_embedder_factory: Callable[[], Embedder] | None = None,
    face_engine_factory: Callable[[], FaceEngine] | None = None,
    ocr_engine_factory: Callable[[], OcrEngine] | None = None,
    hmac_store_factory: Callable[[], KeyStore] | None = None,
    disk_free: DiskFree | None = None,
    opener: Opener | None = None,
    tier_runner: TierRunner | None = None,
) -> typer.Typer:
    """Build the app. Tests pass a fake key store and fakes; the real app passes the OS keyring."""
    real = _real_factories()
    factories = Factories(
        text_embedder=text_embedder_factory or real.text_embedder,
        image_embedder=image_embedder_factory or real.image_embedder,
        face_engine=face_engine_factory or real.face_engine,
        ocr_engine=ocr_engine_factory or real.ocr_engine,
        hmac_store=hmac_store_factory or real.hmac_store,
    )
    app = typer.Typer(no_args_is_help=True, add_completion=False)

    @app.callback()
    def main() -> None:
        """PixelPal: a local memory for your photo gallery."""

    _register_init_doctor(app, store_factory, disk_free)
    _register_backup_recover(app, store_factory)
    _register_scan(app, store_factory, factories)
    _register_forget(app, store_factory, factories)
    _register_facts(app, store_factory)
    _register_index(app, store_factory, factories)
    _register_ask(app, store_factory, factories)
    _register_people_review(app, store_factory)
    _register_correct(app, store_factory)
    _register_pin(app, store_factory, factories)
    _register_places_episodes(app, store_factory)
    _register_explain(app, store_factory)
    _register_docs(app, store_factory, factories, opener or _default_opener)
    _register_serve(app, store_factory, factories)
    _register_launcher(app, store_factory, factories)
    _register_eval(app, tier_runner)
    return app


app = make_app(KeyringStore)
