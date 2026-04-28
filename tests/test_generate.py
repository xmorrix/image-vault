"""Tests for vault generate command (mocked fal_client)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from vault.cli import cli
from vault.core.db import find_by_prompt_hash, get_db, init_db


@pytest.fixture()
def vault_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    init_db(tmp_path)
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    return tmp_path


def _fake_fal_result(output_dir: Path) -> dict:
    """Return a fake fal_client.subscribe result with a local file URL."""
    img = output_dir / "fake.png"
    img.write_bytes(b"\x89PNG\r\n")
    return {"images": [{"url": img.as_uri()}]}


def test_generate_creates_record(vault_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    images_dir = vault_env / "images"

    fake_result = {"images": [{"url": (images_dir / "fake.png").as_uri()}]}
    (images_dir / "fake.png").write_bytes(b"PNG")

    with patch("fal_client.subscribe", return_value=fake_result):
        runner = CliRunner()
        result = runner.invoke(cli, ["generate", "a bright meeting room"])

    assert result.exit_code == 0, result.output
    conn = get_db(vault_env)
    rows = conn.execute("SELECT * FROM images").fetchall()
    assert len(rows) == 1
    assert rows[0]["prompt"] == "a bright meeting room"
    assert rows[0]["source"] == "generated"


def test_generate_deduplicates(vault_env: Path) -> None:
    images_dir = vault_env / "images"
    fake_png = images_dir / "fake.png"
    fake_png.write_bytes(b"PNG")
    fake_result = {"images": [{"url": fake_png.as_uri()}]}

    runner = CliRunner()
    with patch("fal_client.subscribe", return_value=fake_result) as mock_sub:
        runner.invoke(cli, ["generate", "same prompt"])
        runner.invoke(cli, ["generate", "same prompt"])

    # API should only be called once
    assert mock_sub.call_count == 1


def test_generate_json_output(vault_env: Path) -> None:
    images_dir = vault_env / "images"
    fake_png = images_dir / "fake.png"
    fake_png.write_bytes(b"PNG")
    fake_result = {"images": [{"url": fake_png.as_uri()}]}

    runner = CliRunner()
    with patch("fal_client.subscribe", return_value=fake_result):
        result = runner.invoke(cli, ["generate", "--json", "json test"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["status"] == "generated"
    assert "id" in data
    assert "file" in data
