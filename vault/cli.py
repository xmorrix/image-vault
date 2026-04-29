"""image-vault CLI root group."""

from __future__ import annotations

import click
from dotenv import load_dotenv

from vault.commands.generate_cmd import generate_cmd
from vault.commands.import_cmd import import_cmd
from vault.commands.init_cmd import clean_cmd, init_cmd, stats_cmd
from vault.commands.list_cmd import list_cmd, show_cmd
from vault.commands.resolve_cmd import resolve_cmd
from vault.commands.search_cmd import search_cmd

load_dotenv()


@click.group()
@click.version_option(package_name="image-vault")
def cli() -> None:
    """image-vault — AI image asset manager."""


cli.add_command(init_cmd)
cli.add_command(clean_cmd)
cli.add_command(stats_cmd)
cli.add_command(generate_cmd)
cli.add_command(list_cmd)
cli.add_command(show_cmd)
cli.add_command(resolve_cmd)
cli.add_command(search_cmd)
cli.add_command(import_cmd)
