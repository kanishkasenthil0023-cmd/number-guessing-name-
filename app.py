"""Flask backend for the Number Guessing Game website."""

from __future__ import annotations

import json
import os
import re
import secrets
import uuid
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, render_template, request, session

from db import (
    DEFAULT_DB_PATH,
    db_session,
    ensure_player,
    get_latest_round,
    get_recent_rounds,
    get_round_guesses,
    init_db,
)

MIN_NUMBER = 1
MAX_NUMBER = 100
MAX_ATTEMPTS = 7
MAX_HINTS = 3

FEEDBACK_MESSAGES = {
    "too_low": "Too Low! Try a Higher Number.",
    "too_high": "Too High! Try a Lower Number.",
    "correct": "Congratulations! You Guessed the Correct Number!",
    "game_over": "Game Over! Better Luck Next Time.",
}

WHOLE_NUMBER_RE = re.compile(r"^[+-]?\d+$")


def calculate_score(attempts_used: int) -> int:
    """Compute points awarded for a won round (100 for 1st attempt down to 40 for 7th)."""
    if 1 <= attempts_used <= MAX_ATTEMPTS:
        return 100 - (attempts_used - 1) * 10
    return 0


def parse_guess(raw_value: Any) -> tuple[int | None, str | None]:
    """Validate and parse a user guess into a whole number between 1 and 100."""
    if raw_value is None:
        return None, "Please enter a guess before submitting."

    if isinstance(raw_value, bool):
        return None, "Invalid input! Please enter a whole number between 1 and 100."

    if isinstance(raw_value, int):
        value = raw_value
    elif isinstance(raw_value, float):
        return None, "Invalid input! Please enter a whole number (no decimals) between 1 and 100."
    elif isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if not cleaned:
            return None, "Please enter a guess before submitting."
        if not WHOLE_NUMBER_RE.fullmatch(cleaned):
            return None, "Invalid input! Please enter a whole number between 1 and 100."
        value = int(cleaned)
    else:
        return None, "Invalid input! Please enter a whole number between 1 and 100."

    if value < MIN_NUMBER or value > MAX_NUMBER:
        return None, f"Out of range! Please enter a number between {MIN_NUMBER} and {MAX_NUMBER}."

    return value, None


def generate_hint(secret_number: int, hint_index: int, last_guess: int | None) -> str:
    """Generate a non-spoiling clue for the given hint tier (0, 1, or 2)."""
    if hint_index == 0:
        parity = "even" if secret_number % 2 == 0 else "odd"
        half_label = "lower half (1–50)" if secret_number <= 50 else "upper half (51–100)"
        return f"Clue 1: The secret number is {parity} and lies in the {half_label}."

    if hint_index == 1:
        if secret_number <= 25:
            quarter = "1–25"
        elif secret_number <= 50:
            quarter = "26–50"
        elif secret_number <= 75:
            quarter = "51–75"
        else:
            quarter = "76–100"

        if secret_number % 5 == 0:
            div_clue = "is a multiple of 5"
        elif secret_number % 3 == 0:
            div_clue = "is divisible by 3 (and not by 5)"
        else:
            div_clue = "is not divisible by 3 or 5"
        return f"Clue 2: It sits in the {quarter} range and {div_clue}."

    if last_guess is not None:
        diff = abs(secret_number - last_guess)
        if diff <= 5:
            proximity = "Scorching hot! Your latest guess is within 5 of the secret number."
        elif diff <= 12:
            proximity = "Very warm! Your latest guess is within 12 of the secret number."
        elif diff <= 25:
            proximity = "Getting warmer — within 25 of your latest guess."
        else:
            proximity = "Still chilly — more than 25 away from your latest guess."
        return f"Clue 3: {proximity}"

    digit_sum = sum(int(ch) for ch in str(secret_number))
    digit_sum_parity = "even" if digit_sum % 2 == 0 else "odd"
    size_label = "single-digit (1–9)" if secret_number < 10 else "two-or-more-digit (10–100)"
    return f"Clue 3: It is a {size_label} number whose digits sum to an {digit_sum_parity} number."


def _get_or_create_player_id() -> str:
    """Retrieve or assign a persistent player identifier in the signed Flask session."""
    player_id = session.get("player_id")
    if not isinstance(player_id, str) or not player_id:
        player_id = str(uuid.uuid4())
        session["player_id"] = player_id
        session.permanent = True
    return player_id


def _serialize_state(conn: Any, player_id: str) -> dict[str, Any]:
    """Build the client-safe JSON representation of the player's game state."""
    player = ensure_player(conn, player_id)
    latest_round = get_latest_round(conn, player_id)
    recent_rows = get_recent_rounds(conn, player_id, limit=8)

    round_payload: dict[str, Any] | None = None
    if latest_round is not None:
        guesses_rows = get_round_guesses(conn, latest_round["id"])
        is_finished = latest_round["status"] in ("won", "lost")
        hints = json.loads(latest_round["hints_json"] or "[]")
        round_payload = {
            "round_number": latest_round["round_number"],
            "status": latest_round["status"],
            "attempts_used": latest_round["attempts_used"],
            "max_attempts": latest_round["max_attempts"],
            "attempts_remaining": max(
                0, latest_round["max_attempts"] - latest_round["attempts_used"]
            ),
            "score_awarded": latest_round["score_awarded"],
            "hints_used": latest_round["hints_used"],
            "max_hints": MAX_HINTS,
            "hints": hints,
            "guesses": [
                {
                    "attempt_number": row["attempt_number"],
                    "guess": row["guess_value"],
                    "feedback": row["feedback"],
                }
                for row in guesses_rows
            ],
            # Never expose the secret number before the round finishes.
            "secret_number": latest_round["secret_number"] if is_finished else None,
        }

    return {
        "stats": {
            "total_score": player["total_score"],
            "rounds_played": player["rounds_played"],
            "rounds_won": player["rounds_won"],
            "rounds_lost": player["rounds_lost"],
            "current_round": latest_round["round_number"] if latest_round else 0,
        },
        "round": round_payload,
        "recent_rounds": [
            {
                "round_number": row["round_number"],
                "secret_number": row["secret_number"],
                "status": row["status"],
                "attempts_used": row["attempts_used"],
                "max_attempts": row["max_attempts"],
                "score_awarded": row["score_awarded"],
            }
            for row in recent_rows
        ],
    }


def _resolve_secret_key() -> str:
    """Return an application secret key from env or a local generated key file."""
    env_key = os.environ.get("FLASK_SECRET_KEY") or os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_file = Path(__file__).resolve().parent / ".flask_secret"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored
    generated = secrets.token_hex(32)
    try:
        key_file.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    """Application factory for creating and configuring the Flask app."""
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=_resolve_secret_key(),
        DATABASE=str(DEFAULT_DB_PATH),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    if test_config:
        app.config.update(test_config)

    init_db(app.config["DATABASE"])

    @app.get("/")
    def index() -> str:
        """Render the single-page Number Guessing Game dashboard."""
        _get_or_create_player_id()
        return render_template("index.html")

    @app.get("/api/health")
    def health() -> Any:
        """Simple health check endpoint."""
        return jsonify({"status": "ok"})

    @app.get("/api/game/state")
    def get_state() -> Any:
        """Return the current player's stats, active/last round, and history."""
        player_id = _get_or_create_player_id()
        with db_session(app.config["DATABASE"]) as conn:
            state = _serialize_state(conn, player_id)
        return jsonify(state)

    @app.post("/api/game/start")
    def start_game() -> Any:
        """Start a new round with a server-generated secret number in 1..100."""
        player_id = _get_or_create_player_id()
        with db_session(app.config["DATABASE"]) as conn:
            ensure_player(conn, player_id)
            latest_round = get_latest_round(conn, player_id)

            if latest_round is None or latest_round["status"] != "active":
                next_round_num = (latest_round["round_number"] + 1) if latest_round else 1
                secret_number = secrets.randbelow(MAX_NUMBER - MIN_NUMBER + 1) + MIN_NUMBER
                conn.execute(
                    """
                    INSERT INTO rounds (
                        player_id, round_number, secret_number, status, attempts_used, max_attempts
                    ) VALUES (?, ?, ?, 'active', 0, ?)
                    """,
                    (player_id, next_round_num, secret_number, MAX_ATTEMPTS),
                )

            state = _serialize_state(conn, player_id)
        return jsonify(state), 200

    @app.post("/api/game/guess")
    def submit_guess() -> Any:
        """Validate and evaluate a guess for the active round."""
        player_id = _get_or_create_player_id()
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Invalid request payload. Expected JSON."}), 400

        guess_value, error_msg = parse_guess(payload.get("guess"))
        if error_msg is not None or guess_value is None:
            return jsonify({"error": error_msg}), 400

        with db_session(app.config["DATABASE"]) as conn:
            ensure_player(conn, player_id)
            active_round = get_latest_round(conn, player_id)

            if active_round is None or active_round["status"] != "active":
                return (
                    jsonify(
                        {"error": "No active round. Click Start Game or Play Again to begin."}
                    ),
                    400,
                )

            existing_guesses = get_round_guesses(conn, active_round["id"])
            if any(row["guess_value"] == guess_value for row in existing_guesses):
                return (
                    jsonify(
                        {
                            "error": f"You already guessed {guess_value} in this round! Try a different number."
                        }
                    ),
                    400,
                )

            attempts_used = active_round["attempts_used"] + 1
            secret_number = active_round["secret_number"]

            if guess_value < secret_number:
                feedback_code = "too_low"
            elif guess_value > secret_number:
                feedback_code = "too_high"
            else:
                feedback_code = "correct"

            conn.execute(
                """
                INSERT INTO guesses (round_id, attempt_number, guess_value, feedback)
                VALUES (?, ?, ?, ?)
                """,
                (active_round["id"], attempts_used, guess_value, feedback_code),
            )

            if feedback_code == "correct":
                new_status = "won"
                score_awarded = calculate_score(attempts_used)
                message = FEEDBACK_MESSAGES["correct"]
                conn.execute(
                    """
                    UPDATE rounds
                    SET attempts_used = ?, status = 'won', score_awarded = ?, completed_at = datetime('now')
                    WHERE id = ?
                    """,
                    (attempts_used, score_awarded, active_round["id"]),
                )
                conn.execute(
                    """
                    UPDATE players
                    SET total_score = total_score + ?,
                        rounds_played = rounds_played + 1,
                        rounds_won = rounds_won + 1,
                        updated_at = datetime('now')
                    WHERE player_id = ?
                    """,
                    (score_awarded, player_id),
                )
            elif attempts_used >= active_round["max_attempts"]:
                new_status = "lost"
                score_awarded = 0
                message = FEEDBACK_MESSAGES["game_over"]
                conn.execute(
                    """
                    UPDATE rounds
                    SET attempts_used = ?, status = 'lost', score_awarded = 0, completed_at = datetime('now')
                    WHERE id = ?
                    """,
                    (attempts_used, active_round["id"]),
                )
                conn.execute(
                    """
                    UPDATE players
                    SET rounds_played = rounds_played + 1,
                        rounds_lost = rounds_lost + 1,
                        updated_at = datetime('now')
                    WHERE player_id = ?
                    """,
                    (player_id,),
                )
            else:
                new_status = "active"
                score_awarded = 0
                message = FEEDBACK_MESSAGES[feedback_code]
                conn.execute(
                    "UPDATE rounds SET attempts_used = ? WHERE id = ?",
                    (attempts_used, active_round["id"]),
                )

            state = _serialize_state(conn, player_id)

        return (
            jsonify(
                {
                    "feedback": feedback_code,
                    "message": message,
                    "round_status": new_status,
                    "score_awarded": score_awarded,
                    "guess": guess_value,
                    "state": state,
                }
            ),
            200,
        )

    @app.post("/api/game/hint")
    def request_hint() -> Any:
        """Provide a progressive clue for the active round without revealing the answer."""
        player_id = _get_or_create_player_id()
        with db_session(app.config["DATABASE"]) as conn:
            ensure_player(conn, player_id)
            active_round = get_latest_round(conn, player_id)

            if active_round is None or active_round["status"] != "active":
                return (
                    jsonify({"error": "Start a round first to unlock a hint."}),
                    400,
                )

            hints_used = active_round["hints_used"]
            if hints_used >= MAX_HINTS:
                return (
                    jsonify({"error": "All 3 hints for this round have already been used."}),
                    400,
                )

            guesses = get_round_guesses(conn, active_round["id"])
            last_guess = guesses[-1]["guess_value"] if guesses else None
            new_hint = generate_hint(active_round["secret_number"], hints_used, last_guess)

            hints = json.loads(active_round["hints_json"] or "[]")
            hints.append(new_hint)

            conn.execute(
                "UPDATE rounds SET hints_used = ?, hints_json = ? WHERE id = ?",
                (hints_used + 1, json.dumps(hints), active_round["id"]),
            )
            state = _serialize_state(conn, player_id)

        return jsonify({"hint": new_hint, "state": state}), 200

    @app.post("/api/game/reset")
    def reset_game() -> Any:
        """Reset all rounds, guess history, and score for the current player."""
        player_id = _get_or_create_player_id()
        with db_session(app.config["DATABASE"]) as conn:
            ensure_player(conn, player_id)
            conn.execute("DELETE FROM rounds WHERE player_id = ?", (player_id,))
            conn.execute(
                """
                UPDATE players
                SET total_score = 0,
                    rounds_played = 0,
                    rounds_won = 0,
                    rounds_lost = 0,
                    updated_at = datetime('now')
                WHERE player_id = ?
                """,
                (player_id,),
            )
            state = _serialize_state(conn, player_id)

        return jsonify({"message": "Game reset! Score and history cleared.", "state": state}), 200

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=False)
