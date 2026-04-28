"""Tests for vault init command."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from vault.cli import cli


def test_init_creates_db_and_images_dir(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    runner = CliRunner()
    result = runner.invoke(cli, ["init"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "vault.db").exists()
    assert (tmp_path / "images").is_dir()


def test_init_idempotent(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    runner = CliRunner()
    runner.invoke(cli, ["init"])
    result = runner.invoke(cli, ["init"])
    assert result.exit_code == 0, result.output


def test_init_interactive_prompt(tmp_path: Path, monkeypatch) -> None:
    """When VAULT_DIR is unset, init should prompt for directory."""
    monkeypatch.delenv("VAULT_DIR", raising=False)
    runner = CliRunner()
    result = runner.invoke(cli, ["init"], input=str(tmp_path) + "\n")
    assert result.exit_code == 0, result.output
    assert (tmp_path / "vault.db").exists()
