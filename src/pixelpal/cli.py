"""The `pp` command line. No business logic here: commands call into the library."""

import importlib
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, NoReturn, Protocol

import typer

from pixelpal.config import Settings
from pixelpal.db.backup import backup_database
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.db.init import AlreadyInitialisedError, init_database
from pixelpal.db.session import open_migrated_writer
from pixelpal.db.sql import SQL_DIR
from pixelpal.db.writer import Writer
from pixelpal.doctor import DiskFree, exit_code, format_report, run_doctor
from pixelpal.logs import configure_logging
from pixelpal.security.keys import (
    InvalidRecoveryCodeError,
    KeyringStore,
    KeyStore,
    key_from_recovery_code,
)


class EvalOutcome(Protocol):
    """What `pp eval` needs from a tier run. The eval code stays outside `src` (typed here)."""

    report: str
    passed: bool
    gates: Any


class TierRunner(Protocol):
    def __call__(self, tier: int, *, seed: int, out_dir: Path | None) -> EvalOutcome: ...


def _refuse(message: str, prefix: str = "Not changed") -> NoReturn:
    typer.echo(f"{prefix}: {message}", err=True)
    raise typer.Exit(code=1)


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


def _open_writer(store_factory: Callable[[], KeyStore], prefix: str) -> Writer:
    """Open the writer with the keyring key, or stop with a clear error and exit code 1."""
    settings = Settings()
    key = store_factory().get_key()
    if key is None or not settings.db_path.exists():
        _refuse("no key in the key store, or no database. Run `pp init` first.", prefix)
    try:
        return open_migrated_writer(settings.db_path, key)
    except (WrongKeyError, InvalidKeyError):
        _refuse("the stored key does not open the database.", prefix)


def _register_serve(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command()
    def serve() -> None:
        """Start the local web UI and open the browser."""
        from pixelpal.api.launch import PortBusyError
        from pixelpal.api.launch import serve as serve_ui
        from pixelpal.api.state import AppState

        configure_logging()
        with _open_writer(store_factory, "Serve failed") as writer:
            state = AppState(Settings(), writer, clock=lambda: datetime.now(UTC))
            try:
                serve_ui(state)
            except PortBusyError as error:
                _refuse(str(error), "Serve failed")


def _register_launcher(app: typer.Typer, store_factory: Callable[[], KeyStore]) -> None:
    @app.command()
    def launcher() -> None:
        """Start the floating launcher: a global hotkey opens a small search window."""
        from pixelpal.api.launch import PortBusyError
        from pixelpal.api.state import AppState
        from pixelpal.launcher.app import HotkeyConflictError
        from pixelpal.launcher.hotkey import HotkeyError
        from pixelpal.launcher.run import run_launcher

        configure_logging()
        with _open_writer(store_factory, "Launcher failed") as writer:
            state = AppState(Settings(), writer, clock=lambda: datetime.now(UTC))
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
    disk_free: DiskFree | None = None,
    tier_runner: TierRunner | None = None,
) -> typer.Typer:
    """Build the app. Tests pass a fake key store; the real app passes the OS keyring."""
    app = typer.Typer(no_args_is_help=True, add_completion=False)

    @app.callback()
    def main() -> None:
        """PixelPal: a local memory for your files."""

    _register_init_doctor(app, store_factory, disk_free)
    _register_backup_recover(app, store_factory)
    _register_serve(app, store_factory)
    _register_launcher(app, store_factory)
    _register_eval(app, tier_runner)
    return app


app = make_app(KeyringStore)


if __name__ == "__main__":
    app()
