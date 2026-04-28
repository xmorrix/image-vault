"""vault generate command."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from pathlib import Path

import click
from rich.console import Console

from vault.core.db import add_tags, find_by_prompt_hash, get_db, insert_image
from vault.core.generate import generate_image

console = Console()


def _prompt_hash(prompt: str) -> str:
    return hashlib.md5(prompt.encode()).hexdigest()[:8]


@click.command("generate")
@click.argument("prompt")
@click.option("--size", default="1792x1024", show_default=True, help="Image size WxH")
@click.option("--model", default=None, help="Override model (e.g. fal-ai/flux-2/klein/9b)")
@click.option("--provider", default="fal", show_default=True, type=click.Choice(["fal", "openai"]))
@click.option("--tag", default=None, help="Comma-separated tags to attach")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def generate_cmd(
    prompt: str,
    size: str,
    model: str | None,
    provider: str,
    tag: str | None,
    as_json: bool,
) -> None:
    """Generate an image from PROMPT and add it to the vault."""
    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    ph = _prompt_hash(prompt)
    existing = find_by_prompt_hash(conn, ph)
    if existing:
        if as_json:
            click.echo(json.dumps({"status": "hit", "id": existing["id"], "file": existing["file"]}, ensure_ascii=False))
        else:
            console.print(f"[yellow]Hit![/yellow] Reusing existing image [cyan]{existing['id']}[/cyan]")
            console.print(f"  [dim]{existing['file']}[/dim]")
        return

    if not as_json:
        console.print(f"[dim]Generating…[/dim] [italic]{prompt[:60]}[/italic]")

    result = generate_image(
        prompt=prompt,
        output_dir=vault_dir / "images",
        size=size,
        model=model,
        provider=provider,
    )

    image_id = f"img_{secrets.token_hex(4)}"
    record = {
        "id": image_id,
        "file": result["file"],
        "source": "generated",
        "prompt": prompt,
        "prompt_hash": result["prompt_hash"],
        "file_hash": "",
        "model": result["model"],
        "width": result["width"],
        "height": result["height"],
        "auto_description": None,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "used_count": 0,
    }
    insert_image(conn, record)

    if tag:
        tags = [t.strip() for t in tag.split(",") if t.strip()]
        add_tags(conn, image_id, tags, source="manual")

    if as_json:
        click.echo(json.dumps({"status": "generated", "id": image_id, "file": result["file"]}, ensure_ascii=False))
    else:
        console.print(f"[green]✓[/green] Saved [cyan]{image_id}[/cyan] → {result['file']}")


def _require_vault_dir() -> Path:
    vault = os.environ.get("VAULT_DIR")
    if not vault:
        raise click.ClickException("VAULT_DIR is not set. Run `vault init` first and set the env var.")
    return Path(vault).expanduser()
