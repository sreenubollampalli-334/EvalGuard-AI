"""SQLite checkpoint persistence lifecycle for LangGraph (checkpointing ONLY)."""

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.config import REPO_ROOT


def resolve_checkpoint_path(configured_path: str) -> Path:
    """Resolve CHECKPOINT_PATH relative to repository root when relative."""
    p = Path(configured_path)
    resolved = p if p.is_absolute() else (REPO_ROOT / p)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    return resolved


@contextmanager
def open_sqlite_checkpointer(configured_path: str) -> Generator[SqliteSaver, None, None]:
    """Initialize and cleanly close a LangGraph SqliteSaver checkpointer.

    MySQL remains the authoritative store of all execution and evaluation records.
    This SQLite DB holds ONLY minimal graph checkpoint state under storage/.
    """
    path = resolve_checkpoint_path(configured_path)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    try:
        saver = SqliteSaver(conn)
        saver.setup()
        yield saver
    finally:
        conn.close()
