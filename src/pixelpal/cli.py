"""The `pp` command line. No business logic here: commands call into the library."""

from collections.abc import Callable

import typer

from pixelpal.config import Settings
from pixelpal.db.init import AlreadyInitialisedError, init_database
from pixelpal.db.sql import SQL_DIR
from pixelpal.doctor import exit_code, format_report, run_doctor
from pixelpal.security.keys import KeyringStore, KeyStore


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
            typer.echo(f"Not changed: {error}", err=True)
            raise typer.Exit(code=1) from error
        typer.echo("Database created. Write down this recovery code. It is shown only once:")
        typer.echo(code)

    @app.command()
    def doctor() -> None:
        """Check that this machine can run PixelPal."""
        results = run_doctor(Settings(), store_factory())
        typer.echo(format_report(results))
        raise typer.Exit(code=exit_code(results))

    return app


app = make_app(KeyringStore)
