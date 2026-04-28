"""Integration tests for vault resolve command (mocked fal_client)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml
from click.testing import CliRunner

from vault.cli import cli
from vault.core.db import find_by_prompt_hash, get_db, init_db, insert_image


@pytest.fixture()
def vault_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    init_db(tmp_path)
    monkeypatch.setenv("VAULT_DIR", str(tmp_path))
    return tmp_path


def _sample_yaml(tmp_path: Path) -> Path:
    data = {
        "slides": [
            {
                "type": "rich-content",
                "title": "Meeting",
                "heroImage": {"placeholder": "bright meeting room photo"},
            },
            {"blocks": [{"type": "image", "placeholder": "data analytics dashboard", "aspectRatio": "16:9"}]},
        ]
    }
    p = tmp_path / "demo.yaml"
    p.write_text(yaml.dump(data, allow_unicode=True), encoding="utf-8")
    return p


def _fake_fal_result(output_dir: Path, filename: str = "fake.png") -> dict:
    img = output_dir / filename
    img.write_bytes(b"\x89PNG\r\n")
    return {"images": [{"url": img.as_uri()}]}


# ---------------------------------------------------------------------------
# dry run
# ---------------------------------------------------------------------------


def test_resolve_dry_run(vault_env: Path) -> None:
    yaml_file = _sample_yaml(vault_env)
    runner = CliRunner()
    with patch("fal_client.subscribe") as mock_sub:
        result = runner.invoke(cli, ["resolve", str(yaml_file), "--dry-run"])
    assert result.exit_code == 0, result.output
    mock_sub.assert_not_called()
    assert "bright meeting room photo" in result.output


def test_resolve_dry_run_json(vault_env: Path) -> None:
    yaml_file = _sample_yaml(vault_env)
    runner = CliRunner()
    with patch("fal_client.subscribe"):
        result = runner.invoke(cli, ["resolve", str(yaml_file), "--dry-run", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["dry_run"] is True
    assert len(data["prompts"]) == 2


# ---------------------------------------------------------------------------
# all miss — generates everything
# ---------------------------------------------------------------------------


def test_resolve_all_miss(vault_env: Path) -> None:
    yaml_file = _sample_yaml(vault_env)
    images_dir = vault_env / "images"
    counter = {"n": 0}

    def fake_subscribe(model, arguments):
        counter["n"] += 1
        img = images_dir / f"fake_{counter['n']}.png"
        img.write_bytes(b"\x89PNG\r\n")
        return {"images": [{"url": img.as_uri()}]}

    runner = CliRunner()
    with patch("fal_client.subscribe", side_effect=fake_subscribe):
        result = runner.invoke(cli, ["resolve", str(yaml_file)])

    assert result.exit_code == 0, result.output
    assert counter["n"] == 2  # two placeholders → two API calls

    # resolved YAML was written
    resolved = yaml_file.parent / "demo.resolved.yaml"
    assert resolved.exists()

    loaded = yaml.safe_load(resolved.read_text())
    # heroImage should now have a path key
    assert "path" in loaded["slides"][0]["heroImage"]
    assert "placeholder" not in loaded["slides"][0]["heroImage"]


# ---------------------------------------------------------------------------
# all hit — no API calls
# ---------------------------------------------------------------------------


def test_resolve_all_hit(vault_env: Path) -> None:
    """Pre-populate DB so all placeholders are cache hits — no API calls."""
    import hashlib
    import secrets

    yaml_file = _sample_yaml(vault_env)
    conn = get_db(vault_env)
    images_dir = vault_env / "images"

    prompts = ["bright meeting room photo", "data analytics dashboard"]
    for prompt in prompts:
        ph = hashlib.md5(prompt.encode()).hexdigest()[:8]
        img_id = f"img_{secrets.token_hex(4)}"
        img_file = images_dir / f"{img_id}.png"
        img_file.write_bytes(b"PNG")
        insert_image(
            conn,
            {
                "id": img_id,
                "file": str(img_file),
                "source": "generated",
                "prompt": prompt,
                "prompt_hash": ph,
                "file_hash": "",
                "model": "fal-ai/flux-2/klein/9b",
                "width": 1792,
                "height": 1024,
                "auto_description": None,
                "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "used_count": 0,
            },
        )

    runner = CliRunner()
    with patch("fal_client.subscribe") as mock_sub:
        result = runner.invoke(cli, ["resolve", str(yaml_file)])

    assert result.exit_code == 0, result.output
    mock_sub.assert_not_called()

    # used_count should be incremented
    for prompt in prompts:
        ph = hashlib.md5(prompt.encode()).hexdigest()[:8]
        row = find_by_prompt_hash(conn, ph)
        assert row["used_count"] == 1


# ---------------------------------------------------------------------------
# custom output path
# ---------------------------------------------------------------------------


def test_resolve_custom_output(vault_env: Path, tmp_path: Path) -> None:
    yaml_file = _sample_yaml(vault_env)
    out = tmp_path / "out.yaml"
    images_dir = vault_env / "images"
    counter = {"n": 0}

    def fake_subscribe(model, arguments):
        counter["n"] += 1
        img = images_dir / f"fake_{counter['n']}.png"
        img.write_bytes(b"PNG")
        return {"images": [{"url": img.as_uri()}]}

    runner = CliRunner()
    with patch("fal_client.subscribe", side_effect=fake_subscribe):
        result = runner.invoke(cli, ["resolve", str(yaml_file), "-o", str(out)])

    assert result.exit_code == 0, result.output
    assert out.exists()


# ---------------------------------------------------------------------------
# JSON summary output
# ---------------------------------------------------------------------------


def test_resolve_json_summary(vault_env: Path) -> None:
    yaml_file = _sample_yaml(vault_env)
    images_dir = vault_env / "images"
    counter = {"n": 0}

    def fake_subscribe(model, arguments):
        counter["n"] += 1
        img = images_dir / f"fake_{counter['n']}.png"
        img.write_bytes(b"PNG")
        return {"images": [{"url": img.as_uri()}]}

    runner = CliRunner()
    with patch("fal_client.subscribe", side_effect=fake_subscribe):
        result = runner.invoke(cli, ["resolve", str(yaml_file), "--json"])

    assert result.exit_code == 0, result.output
    data = json.loads(result.output)
    assert data["status"] == "ok"
    assert data["placeholders"] == 2
    assert data["generated"] == 2
    assert data["hits"] == 0
