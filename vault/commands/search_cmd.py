"""vault search command — FTS5 full-text search."""

from __future__ import annotations

import json
import os
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from vault.core.db import get_db
from vault.core.search import search_images

console = Console()


def _require_vault_dir() -> Path:
    vault = os.environ.get("VAULT_DIR")
    if not vault:
        raise click.ClickException("VAULT_DIR is not set. Run `vault init` first and set the env var.")
    return Path(vault).expanduser()


@click.command("search")
@click.argument("query")
@click.option("--limit", default=20, show_default=True, type=int, help="Max results")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def search_cmd(query: str, limit: int, as_json: bool) -> None:
    """Search images by prompt, description, or tags (FTS5 full-text search)."""
    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    rows = search_images(conn, query, limit=limit)

    if as_json:
        click.echo(json.dumps([dict(r) for r in rows], ensure_ascii=False, indent=2, default=str))
        return

    if not rows:
        console.print("[dim]No matching images found.[/dim]")
        return

    table = Table(title=f'Search: "{query}"', show_header=True, header_style="bold magenta")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Source", style="dim")
    table.add_column("Prompt / Description", max_width=50)
    table.add_column("Tags")
    table.add_column("Created")

    for r in rows:
        tag_rows = conn.execute("SELECT tag FROM tags WHERE image_id = ? ORDER BY tag", (r["id"],)).fetchall()
        tags = ", ".join(t[0] for t in tag_rows) if tag_rows else "—"
        text = (r["prompt"] or r["auto_description"] or "")[:50]
        table.add_row(r["id"], r["source"], text, tags, (r["created_at"] or "")[:10])

    console.print(table)
