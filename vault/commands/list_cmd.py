"""vault list & vault show commands."""

from __future__ import annotations

import json
import os
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from vault.core.db import get_db

console = Console()


@click.command("list")
@click.option("--tag", default=None, help="Filter by tag")
@click.option("--limit", default=20, show_default=True, type=int)
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def list_cmd(tag: str | None, limit: int, as_json: bool) -> None:
    """List images in the vault."""
    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    if tag:
        rows = conn.execute(
            """
            SELECT i.* FROM images i
            JOIN tags t ON t.image_id = i.id
            WHERE t.tag = ?
            ORDER BY i.created_at DESC
            LIMIT ?
            """,
            (tag, limit),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM images ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()

    if as_json:
        click.echo(
            json.dumps(
                [dict(r) for r in rows],
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )
        return

    table = Table(title="Image Vault", show_header=True, header_style="bold magenta")
    table.add_column("ID", style="cyan", no_wrap=True)
    table.add_column("Prompt", max_width=35)
    table.add_column("Size")
    table.add_column("Model", max_width=20)
    table.add_column("Created")
    table.add_column("Used", justify="right")

    for r in rows:
        size = f"{r['width']}×{r['height']}" if r["width"] else "—"
        table.add_row(
            r["id"],
            (r["prompt"] or "")[:35],
            size,
            (r["model"] or "—").split("/")[-1],
            (r["created_at"] or "")[:10],
            str(r["used_count"]),
        )

    if not rows:
        console.print("[dim]No images found.[/dim]")
    else:
        console.print(table)


@click.command("show")
@click.argument("image_id")
@click.option("--json", "as_json", is_flag=True)
def show_cmd(image_id: str, as_json: bool) -> None:
    """Show full metadata for a single image."""
    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    row = conn.execute("SELECT * FROM images WHERE id = ?", (image_id,)).fetchone()
    if not row:
        raise click.ClickException(f"Image {image_id!r} not found.")

    tag_rows = conn.execute("SELECT tag, source FROM tags WHERE image_id = ? ORDER BY source, tag", (image_id,)).fetchall()

    if as_json:
        data = dict(row)
        data["tags"] = [{"tag": t["tag"], "source": t["source"]} for t in tag_rows]
        click.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))
        return

    info = "\n".join(
        [
            f"[bold]ID:[/bold] {row['id']}",
            f"[bold]File:[/bold] {row['file']}",
            f"[bold]Source:[/bold] {row['source']}",
            f"[bold]Prompt:[/bold] {row['prompt']}",
            f"[bold]Model:[/bold] {row['model'] or '—'}",
            f"[bold]Size:[/bold] {row['width']}×{row['height']}" if row["width"] else "[bold]Size:[/bold] —",
            f"[bold]Created:[/bold] {row['created_at']}",
            f"[bold]Used:[/bold] {row['used_count']}×",
            f"[bold]Description:[/bold] {row['auto_description'] or '—'}",
            f"[bold]Tags:[/bold] {', '.join(t['tag'] for t in tag_rows) or '—'}",
        ]
    )
    console.print(Panel(info, title=f"[cyan]{row['id']}[/cyan]", expand=False))


def _require_vault_dir() -> Path:
    vault = os.environ.get("VAULT_DIR")
    if not vault:
        raise click.ClickException("VAULT_DIR is not set. Run `vault init` first and set the env var.")
    return Path(vault).expanduser()
