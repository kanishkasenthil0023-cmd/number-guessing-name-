"""SQLite persistence layer for the Number Guessing Game."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "game_data.db"


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys enabled."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: str | Path) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success and closes the connection."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | Path = DEFAULT_DB_PATH) -> None:
    """Initialize SQLite tables if they do not already exist."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS players (
                player_id TEXT PRIMARY KEY,
                total_score INTEGER NOT NULL DEFAULT 0,
                rounds_played INTEGER NOT NULL DEFAULT 0,
                rounds_won INTEGER NOT NULL DEFAULT 0,
                rounds_lost INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS rounds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                player_id TEXT NOT NULL,
                round_number INTEGER NOT NULL,
                secret_number INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                attempts_used INTEGER NOT NULL DEFAULT 0,
                max_attempts INTEGER NOT NULL DEFAULT 7,
                score_awarded INTEGER NOT NULL DEFAULT 0,
                hints_used INTEGER NOT NULL DEFAULT 0,
                hints_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                completed_at TEXT,
                FOREIGN KEY (player_id) REFERENCES players(player_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS guesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                round_id INTEGER NOT NULL,
                attempt_number INTEGER NOT NULL,
                guess_value INTEGER NOT NULL,
                feedback TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (round_id) REFERENCES rounds(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_rounds_player
                ON rounds(player_id, round_number DESC);

            CREATE INDEX IF NOT EXISTS idx_guesses_round
                ON guesses(round_id, attempt_number ASC);
            """
        )


def ensure_player(conn: sqlite3.Connection, player_id: str) -> sqlite3.Row:
    """Fetch an existing player record or insert a fresh one."""
    conn.execute(
        "INSERT OR IGNORE INTO players (player_id) VALUES (?)",
        (player_id,),
    )
    row = conn.execute(
        "SELECT * FROM players WHERE player_id = ?",
        (player_id,),
    ).fetchone()
    assert row is not None
    return row


def get_latest_round(conn: sqlite3.Connection, player_id: str) -> sqlite3.Row | None:
    """Return the most recent round for the given player, if any."""
    return conn.execute(
        """
        SELECT * FROM rounds
        WHERE player_id = ?
        ORDER BY round_number DESC, id DESC
        LIMIT 1
        """,
        (player_id,),
    ).fetchone()


def get_round_guesses(conn: sqlite3.Connection, round_id: int) -> list[sqlite3.Row]:
    """Return all guesses recorded for a round in chronological order."""
    return conn.execute(
        """
        SELECT attempt_number, guess_value, feedback, created_at
        FROM guesses
        WHERE round_id = ?
        ORDER BY attempt_number ASC
        """,
        (round_id,),
    ).fetchall()


def get_recent_rounds(
    conn: sqlite3.Connection, player_id: str, limit: int = 8
) -> list[sqlite3.Row]:
    """Return completed rounds for the player's history panel."""
    return conn.execute(
        """
        SELECT round_number, secret_number, status, attempts_used, max_attempts, score_awarded, completed_at
        FROM rounds
        WHERE player_id = ? AND status IN ('won', 'lost')
        ORDER BY round_number DESC
        LIMIT ?
        """,
        (player_id, limit),
    ).fetchall()
