"""vault init & vault stats commands."""

from __future__ import annotations

import os
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from vault.core.db import get_db, init_db
from vault.core.simple_ext import install_simple_extension

console = Console()


@click.command("init")
@click.option("--install-simple", is_flag=True, help="Auto-download and install libsimple tokenizer extension.")
@click.option("--simple-url", default="", help="Override download URL for libsimple zip package.")
def init_cmd(install_simple: bool, simple_url: str) -> None:
    """Initialise (or re-initialise) the image vault."""
    vault_dir = _resolve_vault_dir(interactive_title="Welcome to image-vault 🖼", prompt_label="Vault directory")

    if install_simple:
        try:
            ext_path = install_simple_extension(url=simple_url or None)
        except Exception as exc:
            raise click.ClickException(f"Failed to install libsimple: {exc}") from exc
        console.print(f"[green]✓[/green] Installed [cyan]{ext_path}[/cyan]")

    init_db(vault_dir)

    console.print(f"\n[green]✓[/green] Created [cyan]{vault_dir / 'images'}[/cyan]")
    console.print(f"[green]✓[/green] Initialised [cyan]{vault_dir / 'vault.db'}[/cyan]")

    _print_shell_hint(vault_dir)


@click.command("clean")
@click.option("--yes", is_flag=True, help="Skip confirmation prompt.")
def clean_cmd(yes: bool) -> None:
    """Remove database files created by `vault init` while preserving images."""
    vault_dir = _resolve_vault_dir(interactive_title="Remove image-vault files", prompt_label="Vault directory to clean")

    db_files = [
        vault_dir / "vault.db",
        vault_dir / "vault.db-wal",
        vault_dir / "vault.db-shm",
        vault_dir / "vault.db-journal",
    ]

    existing_files = [p for p in db_files if p.exists()]

    if not existing_files:
        console.print(f"[yellow]![/yellow] Nothing to clean in [cyan]{vault_dir}[/cyan]")
        return

    if not yes:
        click.confirm(
            f"This will remove {vault_dir / 'vault.db'} (images are preserved). Continue?",
            abort=True,
        )

    for path in existing_files:
        path.unlink()
        console.print(f"[green]✓[/green] Removed [cyan]{path}[/cyan]")


def _resolve_vault_dir(*, interactive_title: str, prompt_label: str) -> Path:
    """Resolve vault directory from VAULT_DIR or interactive prompt."""
    env_vault = os.environ.get("VAULT_DIR")
    if env_vault:
        vault_dir = Path(env_vault).expanduser()
        console.print(f"[dim]VAULT_DIR already set → using[/dim] [cyan]{vault_dir}[/cyan]")
        return vault_dir

    console.print(f"\n[bold]{interactive_title}\n")
    default = str(Path("~/Pictures/image-vault").expanduser())
    raw = click.prompt(
        f"{prompt_label} (default: {default})",
        default=default,
        show_default=False,
    )
    return Path(raw).expanduser()


@click.command("stats")
@click.option("--json", "as_json", is_flag=True, help="Output as JSON")
def stats_cmd(as_json: bool) -> None:
    """Show vault statistics."""
    import json

    vault_dir = _require_vault_dir()
    conn = get_db(vault_dir)

    total = conn.execute("SELECT COUNT(*) FROM images").fetchone()[0]
    files = conn.execute("SELECT file FROM images").fetchall()
    total_bytes = sum(Path(r["file"]).stat().st_size for r in files if Path(r["file"]).exists())

    model_rows = conn.execute("SELECT model, COUNT(*) AS cnt FROM images GROUP BY model").fetchall()

    last_row = conn.execute("SELECT created_at FROM images ORDER BY created_at DESC LIMIT 1").fetchone()
    last_created = last_row["created_at"] if last_row else "—"

    if as_json:
        data = {
            "total_images": total,
            "total_size_bytes": total_bytes,
            "models": {r["model"] or "unknown": r["cnt"] for r in model_rows},
            "last_created": last_created,
        }
        click.echo(json.dumps(data, ensure_ascii=False, indent=2))
        return

    table = Table(title="Vault Stats", show_header=True)
    table.add_column("Metric", style="bold")
    table.add_column("Value")
    table.add_row("Total images", str(total))
    table.add_row("Total size", _human_size(total_bytes))
    for r in model_rows:
        table.add_row(f"Model: {r['model'] or 'unknown'}", str(r["cnt"]))
    table.add_row("Last generated", last_created)
    console.print(table)


def _detect_shell() -> str:
    """Return 'fish', 'zsh', 'bash', or 'unknown' based on $SHELL / $0."""
    shell_bin = os.environ.get("SHELL", "")
    for name in ("fish", "zsh", "bash"):
        if name in shell_bin:
            return name
    return "unknown"


def _print_shell_hint(vault_dir: Path) -> None:
    """Print shell-specific instructions for setting VAULT_DIR."""
    shell = _detect_shell()

    if shell == "fish":
        cfg_file = "~/.config/fish/conf.d/vault.fish"
        snippet = f"set -x VAULT_DIR {vault_dir}"
        reload_cmd = f"source {cfg_file}"
        console.print(
            f"\nAdd this to your fish config ([dim]{cfg_file}[/dim]):\n"
            f"\n  [bold]{snippet}[/bold]\n"
            f"\nReload with: [dim]{reload_cmd}[/dim]\n"
        )
    elif shell == "zsh":
        cfg_file = "~/.zshrc"
        snippet = f'export VAULT_DIR="{vault_dir}"'
        reload_cmd = f"source {cfg_file}"
        console.print(
            f"\nAdd this to your zsh config ([dim]{cfg_file}[/dim]):\n"
            f"\n  [bold]{snippet}[/bold]\n"
            f"\nReload with: [dim]{reload_cmd}[/dim]\n"
        )
    elif shell == "bash":
        cfg_file = "~/.bashrc  [dim](or ~/.bash_profile on macOS)[/dim]"
        snippet = f'export VAULT_DIR="{vault_dir}"'
        reload_cmd = "source ~/.bashrc"
        console.print(
            f"\nAdd this to your bash config ([dim]~/.bashrc[/dim]):\n"
            f"\n  [bold]{snippet}[/bold]\n"
            f"\nReload with: [dim]{reload_cmd}[/dim]\n"
        )
    else:
        console.print(f"\nSet the following environment variable in your shell config:\n\n  [bold]VAULT_DIR={vault_dir}[/bold]\n")


def _require_vault_dir() -> Path:
    vault = os.environ.get("VAULT_DIR")
    if not vault:
        raise click.ClickException("VAULT_DIR is not set. Run `vault init` first and set the env var.")
    return Path(vault).expanduser()


def _human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024  # type: ignore[assignment]
    return f"{n:.1f} TB"
