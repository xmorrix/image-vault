"""vault import command — import local images into the vault with vision tagging."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import time
from pathlib import Path

import click
from rich.console import Console
from rich.progress import track

from vault.core.db import add_tags, find_by_file_hash, get_db, insert_image
from vault.core.vision import describe_image

console = Console()

_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}


def _file_hash(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


def _require_vault_dir() -> Path:
    vault = os.environ.get("VAULT_DIR")
    if not vault:
        raise click.ClickException("VAULT_DIR is not set. Run `vault init` first and set the env var.")
    return Path(vault).expanduser()


def _import_one(
    src: Path,
    vault_dir: Path,
    conn,
    manual_tags: list[str],
    skip_existing: bool,
    dry_run: bool,
) -> dict:
    """Import a single image file.  Returns a status dict."""
    fh = _file_hash(src)

    if skip_existing:
        existing = find_by_file_hash(conn, fh)
        if existing:
            return {"file": str(src), "status": "skipped", "id": existing["id"]}

    if dry_run:
        return {"file": str(src), "status": "dry_run"}

    # Copy to vault images dir
    image_id = f"img_{secrets.token_hex(4)}"
    dest = vault_dir / "images" / f"{image_id}{src.suffix.lower()}"
    shutil.copy2(src, dest)

    # Vision description
    try:
        vision_result = describe_image(dest)
        auto_desc = vision_result.get("description", "")
        auto_tags = vision_result.get("tags", [])
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]Warning:[/yellow] vision failed for {src.name}: {exc}")
        auto_desc = ""
        auto_tags = []

    record = {
        "id": image_id,
        "file": str(dest),
        "source": "imported",
        "prompt": "",
        "prompt_hash": "",
        "file_hash": fh,
        "model": None,
        "width": None,
        "height": None,
        "auto_description": auto_desc or None,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "used_count": 0,
    }
    insert_image(conn, record)

    # Auto tags from vision
    if auto_tags:
        add_tags(conn, image_id, auto_tags, source="auto")
    # Manual tags
    if manual_tags:
        add_tags(conn, image_id, manual_tags, source="manual")

    return {"file": str(src), "status": "imported", "id": image_id, "auto_description": auto_desc}


@click.command("import")
@click.argument("path", type=click.Path(exists=True, path_type=Path))
@click.option("--tag", default=None, help="Comma-separated manual tags to attach")
@click.option("--recursive", is_flag=True, help="Recursively scan sub-directories")
@click.option("--skip-existing", is_flag=True, help="Skip files already in vault (by file hash)")
@click.option("--dry-run", is_flag=True, help="List files to process without importing")
@click.option("--json", "as_json", is_flag=True, help="Output summary as JSON")
def import_cmd(
    path: Path,
    tag: str | None,
    recursive: bool,
    skip_existing: bool,
    dry_run: bool,
    as_json: bool,
) -> None:
    """Import image(s) from PATH into the vault with automatic vision tagging."""
    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    manual_tags = [t.strip() for t in tag.split(",") if t.strip()] if tag else []

    # Collect files
    if path.is_file():
        files = [path]
    else:
        glob = "**/*" if recursive else "*"
        files = [f for f in path.glob(glob) if f.is_file() and f.suffix.lower() in _IMAGE_SUFFIXES]

    if not files:
        if as_json:
            click.echo(json.dumps({"status": "ok", "files": 0, "results": []}, ensure_ascii=False))
        else:
            console.print("[dim]No image files found.[/dim]")
        return

    results: list[dict] = []

    iterable = files if as_json else track(files, description="Importing…", console=console)
    for src in iterable:
        result = _import_one(src, vault_dir, conn, manual_tags, skip_existing, dry_run)
        results.append(result)
        # Rate limiting between vision API calls
        if result.get("status") == "imported":
            time.sleep(0.5)

    imported = sum(1 for r in results if r["status"] == "imported")
    skipped = sum(1 for r in results if r["status"] == "skipped")
    dry = sum(1 for r in results if r["status"] == "dry_run")

    if as_json:
        click.echo(
            json.dumps(
                {
                    "status": "ok",
                    "files": len(results),
                    "imported": imported,
                    "skipped": skipped,
                    "dry_run": dry,
                    "results": results,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if dry_run:
            console.print(f"\n[bold]Dry run[/bold] — would import {len(files)} file(s):")
            for r in results:
                console.print(f"  {r['file']}")
        else:
            console.print(f"\n[green]✓[/green] Imported {imported}, skipped {skipped} (of {len(files)} files)")
