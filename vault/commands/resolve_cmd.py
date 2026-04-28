"""vault resolve command — replace YAML placeholders with local image paths."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from pathlib import Path

import click
import yaml
from rich.console import Console
from rich.table import Table

from vault.core.db import find_by_prompt_hash, get_db, increment_used_count, insert_image, add_tags
from vault.core.generate import generate_image
from vault.core.scanner import inject_paths, scan_placeholders

console = Console()


def _prompt_hash(prompt: str) -> str:
    return hashlib.md5(prompt.encode()).hexdigest()[:8]


def _require_vault_dir() -> Path:
    vault = os.environ.get("VAULT_DIR")
    if not vault:
        raise click.ClickException("VAULT_DIR is not set. Run `vault init` first and set the env var.")
    return Path(vault).expanduser()


@click.command("resolve")
@click.argument("yaml_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("-o", "--output", "output_file", default=None, type=click.Path(path_type=Path), help="Output YAML path")
@click.option("--dry-run", is_flag=True, help="Print prompts without calling API")
@click.option("--size", default="1792x1024", show_default=True, help="Image size WxH")
@click.option("--model", default=None, help="Override generation model")
@click.option("--provider", default="fal", show_default=True, type=click.Choice(["fal", "openai"]))
@click.option("--json", "as_json", is_flag=True, help="Output summary as JSON")
def resolve_cmd(
    yaml_file: Path,
    output_file: Path | None,
    dry_run: bool,
    size: str,
    model: str | None,
    provider: str,
    as_json: bool,
) -> None:
    """Resolve placeholder fields in YAML_FILE and output a new YAML with local image paths."""
    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    raw = yaml_file.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)

    slots = scan_placeholders(data)
    if not slots:
        if as_json:
            click.echo(json.dumps({"status": "ok", "placeholders": 0, "resolved": 0}, ensure_ascii=False))
        else:
            console.print("[dim]No placeholder fields found in YAML.[/dim]")
        return

    if dry_run:
        if as_json:
            click.echo(
                json.dumps(
                    {"dry_run": True, "prompts": [{"path": p, "prompt": t} for p, t in slots]},
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            console.print(f"[bold]Dry run[/bold] — {len(slots)} placeholder(s) found:\n")
            for yaml_path, placeholder in slots:
                console.print(f"  [cyan]{yaml_path}[/cyan]  {placeholder}")
        return

    replacements: dict[str, str] = {}
    summary: list[dict] = []

    for yaml_path, placeholder in slots:
        ph = _prompt_hash(placeholder)
        existing = find_by_prompt_hash(conn, ph)

        if existing:
            increment_used_count(conn, existing["id"])
            replacements[yaml_path] = existing["file"]
            summary.append({"path": yaml_path, "status": "hit", "id": existing["id"], "file": existing["file"]})
            if not as_json:
                console.print(f"[green]Hit[/green]  [cyan]{existing['id']}[/cyan]  {placeholder[:50]}")
        else:
            if not as_json:
                console.print(f"[dim]Generate[/dim] {placeholder[:60]}")
            result = generate_image(
                prompt=placeholder,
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
                "prompt": placeholder,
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
            replacements[yaml_path] = result["file"]
            summary.append({"path": yaml_path, "status": "generated", "id": image_id, "file": result["file"]})
            if not as_json:
                console.print(f"[green]✓[/green] Generated [cyan]{image_id}[/cyan] → {result['file']}")

            # Respect rate limits
            time.sleep(1)

    resolved_data = inject_paths(data, replacements)

    if output_file is None:
        stem = yaml_file.stem
        suffix = yaml_file.suffix
        output_file = yaml_file.parent / f"{stem}.resolved{suffix}"

    output_file.write_text(yaml.dump(resolved_data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    hits = sum(1 for s in summary if s["status"] == "hit")
    generated = sum(1 for s in summary if s["status"] == "generated")

    if as_json:
        click.echo(
            json.dumps(
                {
                    "status": "ok",
                    "output": str(output_file),
                    "placeholders": len(slots),
                    "hits": hits,
                    "generated": generated,
                    "items": summary,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        console.print(f"\n[green]✓[/green] Resolved {len(slots)} placeholder(s) — {hits} hit, {generated} generated")
        console.print(f"[green]✓[/green] Written → [cyan]{output_file}[/cyan]")
