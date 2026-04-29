"""Tests for vault/core/db.py."""

from __future__ import annotations

import time
from pathlib import Path

from vault.core.db import (
    add_tags,
    find_by_file_hash,
    find_by_prompt_hash,
    get_db,
    init_db,
    insert_image,
)


def _record(vault_dir: Path, **overrides) -> dict:
    base = {
        "id": "img_test01",
        "file": str(vault_dir / "images" / "test.png"),
        "source": "generated",
        "prompt": "a test prompt",
        "prompt_hash": "abcd1234",
        "file_hash": "filemd5aa",
        "model": "fal-ai/flux-2/klein/9b",
        "width": 1792,
        "height": 1024,
        "auto_description": None,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "used_count": 0,
    }
    base.update(overrides)
    return base


def test_init_db_creates_tables(tmp_path: Path) -> None:
    conn = init_db(tmp_path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','shadow')")}
    assert "images" in tables
    assert "tags" in tables


def test_init_db_idempotent(tmp_path: Path) -> None:
    init_db(tmp_path)
    init_db(tmp_path)  # second call must not raise
    conn = get_db(tmp_path)
    assert conn is not None


def test_init_db_falls_back_when_simple_extension_invalid(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VAULT_SIMPLE_EXT", "/non/existent/libsimple")
    conn = init_db(tmp_path)
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='images_fts'").fetchone()
    assert row is not None
    assert "tokenize='unicode61'" in row[0]


def test_insert_and_find_by_prompt_hash(tmp_vault) -> None:
    vault_dir, conn = tmp_vault
    rec = _record(vault_dir)
    insert_image(conn, rec)

    found = find_by_prompt_hash(conn, "abcd1234")
    assert found is not None
    assert found["id"] == "img_test01"


def test_find_by_prompt_hash_miss(tmp_vault) -> None:
    _, conn = tmp_vault
    assert find_by_prompt_hash(conn, "00000000") is None


def test_insert_and_find_by_file_hash(tmp_vault) -> None:
    vault_dir, conn = tmp_vault
    rec = _record(vault_dir, file_hash="deadbeef")
    insert_image(conn, rec)

    found = find_by_file_hash(conn, "deadbeef")
    assert found is not None
    assert found["id"] == "img_test01"


def test_find_by_file_hash_miss(tmp_vault) -> None:
    _, conn = tmp_vault
    assert find_by_file_hash(conn, "notexist") is None


def test_add_tags_and_query(tmp_vault) -> None:
    vault_dir, conn = tmp_vault
    rec = _record(vault_dir)
    insert_image(conn, rec)

    add_tags(conn, "img_test01", ["会议室", "商务"], source="auto")
    tags = [r[0] for r in conn.execute("SELECT tag FROM tags WHERE image_id = ? ORDER BY tag", ("img_test01",))]
    assert "会议室" in tags
    assert "商务" in tags


def test_add_tags_skips_blank(tmp_vault) -> None:
    vault_dir, conn = tmp_vault
    insert_image(conn, _record(vault_dir))
    add_tags(conn, "img_test01", ["  ", "valid"], source="manual")
    count = conn.execute("SELECT COUNT(*) FROM tags WHERE image_id = ?", ("img_test01",)).fetchone()[0]
    assert count == 1
