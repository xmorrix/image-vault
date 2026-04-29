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


def test_init_with_install_simple_flag(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    called: dict[str, str | None] = {"url": None}

    def _fake_install(url: str | None = None):
        called["url"] = url
        ext = tmp_path / "libsimple.so"
        ext.write_bytes(b"fake")
        return ext

    monkeypatch.setattr("vault.commands.init_cmd.install_simple_extension", _fake_install)

    runner = CliRunner()
    result = runner.invoke(cli, ["init", "--install-simple"])
    assert result.exit_code == 0, result.output
    assert called["url"] is None


def test_init_with_custom_simple_url(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    called: dict[str, str | None] = {"url": None}
    custom_url = "https://example.com/libsimple-custom.zip"

    def _fake_install(url: str | None = None):
        called["url"] = url
        ext = tmp_path / "libsimple.so"
        ext.write_bytes(b"fake")
        return ext

    monkeypatch.setattr("vault.commands.init_cmd.install_simple_extension", _fake_install)

    runner = CliRunner()
    result = runner.invoke(cli, ["init", "--install-simple", "--simple-url", custom_url])
    assert result.exit_code == 0, result.output
    assert called["url"] == custom_url
