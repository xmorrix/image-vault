"""Shared pytest fixtures."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from vault.core.db import init_db


@pytest.fixture()
def tmp_vault(tmp_path: Path):
    """Return an initialised vault dir with an open db connection."""
    conn = init_db(tmp_path)
    return tmp_path, conn
