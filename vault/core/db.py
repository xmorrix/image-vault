"""SQLite connection management, DDL, FTS5, and query helpers."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Any


_DEFAULT_EXT = Path.home() / ".config" / "image-vault" / "libsimple"


def _resolve_ext_path() -> str:
    """Return the extension path to try, or '' when unavailable."""
    from_env = os.environ.get("VAULT_SIMPLE_EXT", "")
    if from_env:
        return from_env
    if (_DEFAULT_EXT.with_suffix(".dylib")).exists() or Path(str(_DEFAULT_EXT) + ".so").exists():
        return str(_DEFAULT_EXT)
    return ""


def _get_tokenizer(conn: sqlite3.Connection) -> str:
    """Load the simple tokenizer extension and return tokenizer name."""
    ext_path = _resolve_ext_path()
    if not ext_path:
        return "unicode61"

    try:
        conn.enable_load_extension(True)
        conn.load_extension(ext_path)
        return "simple"
    except Exception:
        return "unicode61"
    finally:
        conn.enable_load_extension(False)


def load_extension(conn: sqlite3.Connection) -> bool:
    """Load the simple tokenizer extension when available."""
    ext_path = _resolve_ext_path()
    if not ext_path:
        return False

    try:
        conn.enable_load_extension(True)
        conn.load_extension(ext_path)
        return True
    except Exception:
        return False
    finally:
        conn.enable_load_extension(False)


# ---------------------------------------------------------------------------
# Schema
# ---------------------------------------------------------------------------

_DDL_TABLES = """
CREATE TABLE IF NOT EXISTS images (
    id               TEXT PRIMARY KEY,
    file             TEXT NOT NULL,
    source           TEXT NOT NULL,
    prompt           TEXT NOT NULL DEFAULT '',
    prompt_hash      TEXT NOT NULL DEFAULT '',
    file_hash        TEXT NOT NULL DEFAULT '',
    model            TEXT,
    width            INTEGER,
    height           INTEGER,
    auto_description TEXT,
    created_at       TEXT NOT NULL,
    used_count       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tags (
    image_id  TEXT NOT NULL REFERENCES images(id) ON DELETE CASCADE,
    tag       TEXT NOT NULL,
    source    TEXT NOT NULL DEFAULT 'manual'
);
"""

_DDL_FTS_TEMPLATE = """
CREATE VIRTUAL TABLE IF NOT EXISTS images_fts USING fts5(
    id UNINDEXED,
    prompt,
    auto_description,
    tags_text,
    content='images',
    tokenize='{tokenizer}'
);
"""

_DDL_TRIGGERS = """
CREATE TRIGGER IF NOT EXISTS images_ai AFTER INSERT ON images BEGIN
    INSERT INTO images_fts(id, prompt, auto_description, tags_text)
    VALUES (new.id, new.prompt, new.auto_description, '');
END;

CREATE TRIGGER IF NOT EXISTS images_au AFTER UPDATE ON images BEGIN
    INSERT INTO images_fts(images_fts, rowid, id, prompt, auto_description, tags_text)
    VALUES ('delete', old.rowid, old.id, old.prompt, old.auto_description, '');
    INSERT INTO images_fts(id, prompt, auto_description, tags_text)
    VALUES (new.id, new.prompt, new.auto_description, '');
END;

CREATE TRIGGER IF NOT EXISTS images_ad AFTER DELETE ON images BEGIN
    INSERT INTO images_fts(images_fts, rowid, id, prompt, auto_description, tags_text)
    VALUES ('delete', old.rowid, old.id, old.prompt, old.auto_description, '');
END;
"""

_DDL_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_tags_image_id ON tags(image_id);
CREATE INDEX IF NOT EXISTS idx_tags_tag ON tags(tag);
"""


def _db_path(vault_dir: str | Path) -> Path:
    return Path(vault_dir).expanduser() / "vault.db"


def get_db(vault_dir: str | Path) -> sqlite3.Connection:
    """Return a connection to the vault database (must already be initialised)."""
    db_file = _db_path(vault_dir)
    if not db_file.exists():
        raise FileNotFoundError(f"Database not found at {db_file}. Run `vault init` first.")
    conn = sqlite3.connect(str(db_file))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    load_extension(conn)
    return conn


def init_db(vault_dir: str | Path) -> sqlite3.Connection:
    """Create (or migrate) the vault database and return an open connection."""
    vault_dir = Path(vault_dir).expanduser()
    vault_dir.mkdir(parents=True, exist_ok=True)
    (vault_dir / "images").mkdir(exist_ok=True)

    conn = sqlite3.connect(str(_db_path(vault_dir)))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    tokenizer = _get_tokenizer(conn)

    conn.executescript(_DDL_TABLES)
    conn.executescript(_DDL_FTS_TEMPLATE.format(tokenizer=tokenizer))
    conn.executescript(_DDL_TRIGGERS)
    conn.executescript(_DDL_INDEXES)

    conn.commit()
    return conn


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------


def find_by_prompt_hash(conn: sqlite3.Connection, prompt_hash: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM images WHERE prompt_hash = ? LIMIT 1", (prompt_hash,)).fetchone()


def find_by_file_hash(conn: sqlite3.Connection, file_hash: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM images WHERE file_hash = ? LIMIT 1", (file_hash,)).fetchone()


def insert_image(conn: sqlite3.Connection, record: dict[str, Any]) -> None:
    cols = ", ".join(record.keys())
    placeholders = ", ".join("?" * len(record))
    conn.execute(
        f"INSERT INTO images ({cols}) VALUES ({placeholders})",
        list(record.values()),
    )
    conn.commit()


def add_tags(
    conn: sqlite3.Connection,
    image_id: str,
    tags: list[str],
    source: str = "manual",
) -> None:
    conn.executemany(
        "INSERT INTO tags (image_id, tag, source) VALUES (?, ?, ?)",
        [(image_id, t.strip(), source) for t in tags if t.strip()],
    )
    # Rebuild FTS tags_text for this image
    tags_text = " ".join(row[0] for row in conn.execute("SELECT tag FROM tags WHERE image_id = ?", (image_id,)))
    row = conn.execute("SELECT rowid FROM images WHERE id = ?", (image_id,)).fetchone()
    if row:
        conn.execute(
            "INSERT INTO images_fts(images_fts, rowid, id, prompt, auto_description, tags_text) "
            "VALUES ('delete', ?, ?, ?, ?, '')",
            (
                row["rowid"],
                image_id,
                conn.execute("SELECT prompt FROM images WHERE id=?", (image_id,)).fetchone()[0],
                conn.execute("SELECT auto_description FROM images WHERE id=?", (image_id,)).fetchone()[0],
            ),
        )
        conn.execute(
            "INSERT INTO images_fts(id, prompt, auto_description, tags_text) "
            "SELECT id, prompt, auto_description, ? FROM images WHERE id = ?",
            (tags_text, image_id),
        )
    conn.commit()


def increment_used_count(conn: sqlite3.Connection, image_id: str) -> None:
    conn.execute("UPDATE images SET used_count = used_count + 1 WHERE id = ?", (image_id,))
    conn.commit()
