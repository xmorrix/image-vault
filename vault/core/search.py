"""FTS5-based full-text search for the image vault.

Phase 2: SQLite FTS5 search across prompt, auto_description, and tags_text.
Phase 3 will layer CLIP semantic search on top of this interface.
"""

from __future__ import annotations

import sqlite3


def search_images(
    conn: sqlite3.Connection,
    query: str,
    limit: int = 20,
) -> list[sqlite3.Row]:
    """Search images using FTS5 across prompt, auto_description, and tags.

    Returns rows from the ``images`` table ordered by FTS5 rank (best match
    first).  Both ``generated`` and ``imported`` images are searched.
    """
    rows = conn.execute(
        """
        SELECT i.*
        FROM images i
        JOIN images_fts ON images_fts.id = i.id
        WHERE images_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (query, limit),
    ).fetchall()
    return rows
