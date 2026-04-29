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


def test_clean_removes_init_outputs(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    keep_file = tmp_path / "keep.txt"
    keep_file.write_text("keep", encoding="utf-8")
    image_file = tmp_path / "images" / "asset.png"

    runner = CliRunner()
    init_result = runner.invoke(cli, ["init"])
    assert init_result.exit_code == 0, init_result.output
    image_file.write_bytes(b"PNG")

    result = runner.invoke(cli, ["clean", "--yes"])
    assert result.exit_code == 0, result.output
    assert not (tmp_path / "vault.db").exists()
    assert (tmp_path / "images").is_dir()
    assert image_file.exists()
    assert keep_file.exists()
    assert tmp_path.exists()


def test_clean_keeps_images_dir_when_empty(tmp_path: Path, monkeypatch) -> None:
    vault_dir = tmp_path / "my-vault"
    monkeypatch.setenv("VAULT_DIR", str(vault_dir))

    runner = CliRunner()
    init_result = runner.invoke(cli, ["init"])
    assert init_result.exit_code == 0, init_result.output

    result = runner.invoke(cli, ["clean", "--yes"])
    assert result.exit_code == 0, result.output
    assert vault_dir.exists()
    assert (vault_dir / "images").is_dir()


def test_clean_only_removes_db_related_files(tmp_path: Path, monkeypatch) -> None:
    vault_dir = tmp_path / "my-vault"
    monkeypatch.setenv("VAULT_DIR", str(vault_dir))

    runner = CliRunner()
    init_result = runner.invoke(cli, ["init"])
    assert init_result.exit_code == 0, init_result.output

    (vault_dir / "vault.db-wal").write_bytes(b"wal")
    (vault_dir / "vault.db-shm").write_bytes(b"shm")

    result = runner.invoke(cli, ["clean", "--yes"])
    assert result.exit_code == 0, result.output
    assert not (vault_dir / "vault.db").exists()
    assert not (vault_dir / "vault.db-wal").exists()
    assert not (vault_dir / "vault.db-shm").exists()
    assert (vault_dir / "images").is_dir()
