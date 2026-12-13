"""The `pp` command line. No business logic here: commands call into the library."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import NoReturn

import typer

from pixelpal.config import Settings
from pixelpal.db.backup import backup_database
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.db.init import AlreadyInitialisedError, init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.doctor import exit_code, format_report, run_doctor
from pixelpal.ingest.scanner import scan_folders
from pixelpal.ingest.stages import ExifStage, ThumbStage
from pixelpal.ingest.workers import StageReport, run_stage
from pixelpal.logs import configure_logging
from pixelpal.security.keys import (
    InvalidRecoveryCodeError,
    KeyringStore,
    KeyStore,
    key_from_recovery_code,
)


def _refuse(message: str, prefix: str = "Not changed") -> NoReturn:
    typer.echo(f"{prefix}: {message}", err=True)
    raise typer.Exit(code=1)


async def _run_all_stages(writer: Writer, home_tz: str) -> StageReport:
    now = lambda: datetime.now(UTC)  # noqa: E731 - one clock for both stages
    reports = [
        await run_stage(writer, ExifStage(home_tz=home_tz), now),
        await run_stage(writer, ThumbStage(now=now), now),
    ]
    return StageReport(
        done=sum(r.done for r in reports),
        retry_later=sum(r.retry_later for r in reports),
        gave_up=sum(r.gave_up for r in reports),
        no_file=sum(r.no_file for r in reports),
    )


def make_app(store_factory: Callable[[], KeyStore]) -> typer.Typer:
    """Build the app. Tests pass a fake key store; the real app passes the OS keyring."""
    app = typer.Typer(no_args_is_help=True, add_completion=False)

    @app.callback()
    def main() -> None:
        """PixelPal: a local memory for your photo gallery."""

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
        results = run_doctor(Settings(), store_factory())
        typer.echo(format_report(results))
        raise typer.Exit(code=exit_code(results))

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
    def scan() -> None:
        """Look for new, moved and missing photos in your source folders."""
        settings = Settings()
        if not settings.source_folders:
            _refuse("no source folders. Set PP_SOURCE_FOLDERS.", "Scan failed")
        key = store_factory().get_key()
        if key is None or not settings.db_path.exists():
            _refuse("no key in the key store, or no database. Run `pp init` first.", "Scan failed")
        try:
            writer = Writer(settings.db_path, key)
        except (WrongKeyError, InvalidKeyError):
            _refuse("the stored key does not open the database.", "Scan failed")
        with writer:
            report = scan_folders(settings.source_folders, writer, datetime.now(UTC))
        # Counts only: paths and file names are private and never printed (ADR 0010).
        typer.echo(
            f"Scan done: {report.new_photos} new photos, {report.jobs_created} jobs added, "
            f"{report.edited} edited, {report.moved} moved, {report.missing} missing, "
            f"{report.waiting} waiting, {report.unreadable} unreadable, "
            f"{report.folders_not_found} folders not found."
        )

    @app.command()
    def index() -> None:
        """Run the pending jobs (photo time) and stop when none are left."""
        settings = Settings()
        key = store_factory().get_key()
        if key is None or not settings.db_path.exists():
            _refuse("no key in the key store, or no database. Run `pp init` first.", "Index failed")
        try:
            writer = Writer(settings.db_path, key)
        except (WrongKeyError, InvalidKeyError):
            _refuse("the stored key does not open the database.", "Index failed")
        configure_logging()
        with writer:
            report = asyncio.run(_run_all_stages(writer, settings.home_tz))
        typer.echo(
            f"Index done: {report.done} done, {report.retry_later} to retry, "
            f"{report.gave_up} gave up, {report.no_file} waiting for a file."
        )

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

    return app


app = make_app(KeyringStore)
