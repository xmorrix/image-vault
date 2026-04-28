"""Tests for vault import command (mocked vision API)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from vault.cli import cli
from vault.core.db import find_by_file_hash, get_db, init_db


@pytest.fixture()
def vault_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    init_db(tmp_path)
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    monkeypatch.setenv("XIAOMI_API_KEY", "test-key")
    return tmp_path


def _make_image(directory: Path, name: str = "photo.jpg") -> Path:
    img = directory / name
    # Minimal fake JPEG bytes
    img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 16)
    return img


_VISION_RESULT = {
    "description": "一间现代会议室，8人围坐",
    "tags": ["会议室", "商务", "团队"],
    "aspect": "横版",
    "dominant_colors": ["深蓝", "白色"],
}


# ---------------------------------------------------------------------------
# Single file import
# ---------------------------------------------------------------------------


def test_import_single_file(vault_env: Path, tmp_path: Path) -> None:
    img = _make_image(tmp_path)

    with patch("vault.commands.import_cmd.describe_image", return_value=_VISION_RESULT):
        runner = CliRunner()
        result = runner.invoke(cli, ["import", str(img)])

    assert result.exit_code == 0, result.output
    conn = get_db(vault_env)
    rows = conn.execute("SELECT * FROM images").fetchall()
    assert len(rows) == 1
    assert rows[0]["source"] == "imported"
    assert rows[0]["auto_description"] == "一间现代会议室，8人围坐"

    tags = conn.execute("SELECT tag FROM tags WHERE image_id = ?", (rows[0]["id"],)).fetchall()
    tag_names = {t[0] for t in tags}
    assert "会议室" in tag_names
    assert "商务" in tag_names


def test_import_manual_tags(vault_env: Path, tmp_path: Path) -> None:
    img = _make_image(tmp_path)

    with patch("vault.commands.import_cmd.describe_image", return_value=_VISION_RESULT):
        runner = CliRunner()
        result = runner.invoke(cli, ["import", str(img), "--tag", "手动标签A,手动标签B"])

    assert result.exit_code == 0
    conn = get_db(vault_env)
    row = conn.execute("SELECT id FROM images").fetchone()
    tags = conn.execute("SELECT tag, source FROM tags WHERE image_id = ?", (row["id"],)).fetchall()
    manual_tags = {t[0] for t in tags if t[1] == "manual"}
    assert "手动标签A" in manual_tags
    assert "手动标签B" in manual_tags


# ---------------------------------------------------------------------------
# Skip existing (file hash dedup)
# ---------------------------------------------------------------------------


def test_import_skip_existing(vault_env: Path, tmp_path: Path) -> None:
    img = _make_image(tmp_path)

    with patch("vault.commands.import_cmd.describe_image", return_value=_VISION_RESULT):
        runner = CliRunner()
        # First import
        runner.invoke(cli, ["import", str(img)])
        # Second import of same file
        result = runner.invoke(cli, ["import", str(img), "--skip-existing"])

    assert result.exit_code == 0
    conn = get_db(vault_env)
    rows = conn.execute("SELECT * FROM images").fetchall()
    assert len(rows) == 1  # not duplicated


# ---------------------------------------------------------------------------
# Folder import
# ---------------------------------------------------------------------------


def test_import_folder(vault_env: Path, tmp_path: Path) -> None:
    folder = tmp_path / "photos"
    folder.mkdir()
    for i in range(3):
        _make_image(folder, f"photo_{i}.jpg")

    with patch("vault.commands.import_cmd.describe_image", return_value=_VISION_RESULT):
        runner = CliRunner()
        result = runner.invoke(cli, ["import", str(folder)])

    assert result.exit_code == 0
    conn = get_db(vault_env)
    rows = conn.execute("SELECT * FROM images").fetchall()
    assert len(rows) == 3


def test_import_recursive(vault_env: Path, tmp_path: Path) -> None:
    root = tmp_path / "assets"
    (root / "sub").mkdir(parents=True)
    _make_image(root, "top.jpg")
    _make_image(root / "sub", "nested.jpg")

    with patch("vault.commands.import_cmd.describe_image", return_value=_VISION_RESULT):
        runner = CliRunner()
        result = runner.invoke(cli, ["import", str(root), "--recursive"])

    assert result.exit_code == 0
    conn = get_db(vault_env)
    rows = conn.execute("SELECT * FROM images").fetchall()
    assert len(rows) == 2


# ---------------------------------------------------------------------------
# Dry run
# ---------------------------------------------------------------------------


def test_import_dry_run(vault_env: Path, tmp_path: Path) -> None:
    img = _make_image(tmp_path)

    with patch("vault.commands.import_cmd.describe_image") as mock_vision:
        runner = CliRunner()
        result = runner.invoke(cli, ["import", str(img), "--dry-run"])

    assert result.exit_code == 0
    mock_vision.assert_not_called()
    conn = get_db(vault_env)
    assert conn.execute("SELECT COUNT(*) FROM images").fetchone()[0] == 0


# ---------------------------------------------------------------------------
# JSON output
# ---------------------------------------------------------------------------


def test_import_json_output(vault_env: Path, tmp_path: Path) -> None:
    img = _make_image(tmp_path)

    with patch("vault.commands.import_cmd.describe_image", return_value=_VISION_RESULT):
        runner = CliRunner()
        result = runner.invoke(cli, ["import", str(img), "--json"])

    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["status"] == "ok"
    assert data["imported"] == 1
    assert len(data["results"]) == 1
