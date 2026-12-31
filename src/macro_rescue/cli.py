from importlib.metadata import version as package_version

import typer

app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Read, prove and replace a VBA workbook."""


@app.command()
def version() -> None:
    """Print the installed version."""
    typer.echo(package_version("macro-rescue"))
