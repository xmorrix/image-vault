"""image-vault CLI root group."""

from __future__ import annotations

import click

from vault.commands.generate_cmd import generate_cmd
from vault.commands.init_cmd import init_cmd, stats_cmd
from vault.commands.list_cmd import list_cmd, show_cmd


@click.group()
@click.version_option(package_name="image-vault")
def cli() -> None:
    """image-vault — AI image asset manager."""


cli.add_command(init_cmd)
cli.add_command(stats_cmd)
cli.add_command(generate_cmd)
cli.add_command(list_cmd)
cli.add_command(show_cmd)
