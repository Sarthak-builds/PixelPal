"""The `pp` command line. No business logic here: commands call into the library."""

from collections.abc import Callable
from typing import NoReturn

import typer

from pixelpal.config import Settings
from pixelpal.db.backup import backup_database
from pixelpal.db.connection import InvalidKeyError, WrongKeyError, open_encrypted
from pixelpal.db.init import AlreadyInitialisedError, init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.doctor import exit_code, format_report, run_doctor
from pixelpal.security.keys import (
    InvalidRecoveryCodeError,
    KeyringStore,
    KeyStore,
    key_from_recovery_code,
)


def _refuse(message: str, prefix: str = "Not changed") -> NoReturn:
    typer.echo(f"{prefix}: {message}", err=True)
    raise typer.Exit(code=1)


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
