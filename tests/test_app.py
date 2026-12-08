"""Comprehensive automated tests for the Number Guessing Game Flask backend."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import MAX_ATTEMPTS, calculate_score, create_app, generate_hint, parse_guess
from db import db_session, get_latest_round


class NumberGuessingGameTests(unittest.TestCase):
    """End-to-end API and game-logic tests."""

    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_game.db"
        self.app = create_app({"TESTING": True, "DATABASE": str(self.db_path)})
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def _get_secret_from_db(self) -> int:
        with self.client.session_transaction() as sess:
            player_id = sess["player_id"]
        with db_session(self.db_path) as conn:
            row = get_latest_round(conn, player_id)
            assert row is not None
            return int(row["secret_number"])

    def test_home_page_renders(self) -> None:
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        html = resp.get_data(as_text=True)
        self.assertIn("NUMBER GUESSING GAME", html)
        self.assertIn("Test your luck and challenge your mind by guessing the secret number!", html)
        self.assertIn("Start Game", html)
        self.assertIn("How to Play", html)

    def test_random_number_range_and_hidden_before_end(self) -> None:
        seen = set()
        for _ in range(15):
            self.client.post("/api/game/reset")
            resp = self.client.post("/api/game/start")
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            self.assertIsNone(data["round"]["secret_number"])
            self.assertEqual(data["round"]["attempts_remaining"], MAX_ATTEMPTS)
            secret = self._get_secret_from_db()
            self.assertGreaterEqual(secret, 1)
            self.assertLessEqual(secret, 100)
            seen.add(secret)
        self.assertGreater(len(seen), 1)

    def test_too_high_too_low_and_win_scoring(self) -> None:
        for attempt_target in range(1, 8):
            self.client.post("/api/game/reset")
            self.client.post("/api/game/start")
            secret = self._get_secret_from_db()

            wrong_candidates = [n for n in range(1, 101) if n != secret]
            for idx in range(attempt_target - 1):
                guess_val = wrong_candidates[idx]
                resp = self.client.post("/api/game/guess", json={"guess": guess_val})
                self.assertEqual(resp.status_code, 200)
                payload = resp.get_json()
                self.assertEqual(payload["round_status"], "active")
                self.assertIsNone(payload["state"]["round"]["secret_number"])
                if guess_val < secret:
                    self.assertEqual(payload["message"], "Too Low! Try a Higher Number.")
                else:
                    self.assertEqual(payload["message"], "Too High! Try a Lower Number.")

            win_resp = self.client.post("/api/game/guess", json={"guess": secret})
            self.assertEqual(win_resp.status_code, 200)
            win_data = win_resp.get_json()
            self.assertEqual(win_data["round_status"], "won")
            self.assertEqual(
                win_data["message"],
                "Congratulations! You Guessed the Correct Number!",
            )
            expected_points = 100 - (attempt_target - 1) * 10
            self.assertEqual(win_data["score_awarded"], expected_points)
            self.assertEqual(win_data["state"]["stats"]["total_score"], expected_points)
            self.assertEqual(win_data["state"]["round"]["secret_number"], secret)

    def test_seven_attempt_limit_and_game_over(self) -> None:
        self.client.get("/")
        self.client.post("/api/game/start")
        secret = self._get_secret_from_db()
        wrong_guesses = [n for n in range(1, 101) if n != secret][:7]

        for i, guess_val in enumerate(wrong_guesses, start=1):
            resp = self.client.post("/api/game/guess", json={"guess": guess_val})
            self.assertEqual(resp.status_code, 200)
            data = resp.get_json()
            if i < 7:
                self.assertEqual(data["round_status"], "active")
                self.assertEqual(data["state"]["round"]["attempts_remaining"], 7 - i)
            else:
                self.assertEqual(data["round_status"], "lost")
                self.assertEqual(data["message"], "Game Over! Better Luck Next Time.")
                self.assertEqual(data["score_awarded"], 0)
                self.assertEqual(data["state"]["round"]["secret_number"], secret)
                self.assertEqual(data["state"]["stats"]["rounds_played"], 1)
                self.assertEqual(data["state"]["stats"]["rounds_won"], 0)
                self.assertEqual(data["state"]["stats"]["rounds_lost"], 1)
                self.assertEqual(data["state"]["stats"]["total_score"], 0)

        # Further guesses after loss should be rejected.
        extra = self.client.post("/api/game/guess", json={"guess": secret})
        self.assertEqual(extra.status_code, 400)

    def test_multiple_rounds_and_reset(self) -> None:
        self.client.get("/")
        # Round 1: Win on 1st attempt (100 pts)
        self.client.post("/api/game/start")
        secret1 = self._get_secret_from_db()
        r1 = self.client.post("/api/game/guess", json={"guess": secret1}).get_json()
        self.assertEqual(r1["state"]["stats"]["total_score"], 100)
        self.assertEqual(r1["state"]["stats"]["current_round"], 1)

        # Round 2: Win on 2nd attempt (90 pts => total 190)
        self.client.post("/api/game/start")
        secret2 = self._get_secret_from_db()
        wrong = 1 if secret2 != 1 else 2
        self.client.post("/api/game/guess", json={"guess": wrong})
        r2 = self.client.post("/api/game/guess", json={"guess": secret2}).get_json()
        self.assertEqual(r2["state"]["stats"]["total_score"], 190)
        self.assertEqual(r2["state"]["stats"]["rounds_played"], 2)
        self.assertEqual(r2["state"]["stats"]["rounds_won"], 2)
        self.assertEqual(r2["state"]["stats"]["rounds_lost"], 0)
        self.assertEqual(r2["state"]["stats"]["current_round"], 2)
        self.assertEqual(len(r2["state"]["recent_rounds"]), 2)

        # Reset Game
        reset_resp = self.client.post("/api/game/reset")
        self.assertEqual(reset_resp.status_code, 200)
        reset_state = reset_resp.get_json()["state"]
        self.assertEqual(reset_state["stats"]["total_score"], 0)
        self.assertEqual(reset_state["stats"]["rounds_played"], 0)
        self.assertEqual(reset_state["stats"]["rounds_won"], 0)
        self.assertEqual(reset_state["stats"]["rounds_lost"], 0)
        self.assertEqual(reset_state["stats"]["current_round"], 0)
        self.assertIsNone(reset_state["round"])
        self.assertEqual(reset_state["recent_rounds"], [])

    def test_input_validation_and_duplicate_guesses(self) -> None:
        self.client.get("/")
        self.client.post("/api/game/start")
        secret = self._get_secret_from_db()

        invalid_inputs = ["", "   ", None, True, False, 12.5, "12.5", "abc", 0, -3, 101, "101"]
        for bad in invalid_inputs:
            resp = self.client.post("/api/game/guess", json={"guess": bad})
            self.assertEqual(resp.status_code, 400, f"Expected 400 for {bad!r}")

        # Valid guess should consume 1 attempt; duplicate should NOT consume an attempt.
        valid_guess = 50 if secret != 50 else 51
        first = self.client.post("/api/game/guess", json={"guess": valid_guess})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.get_json()["state"]["round"]["attempts_remaining"], 6)

        dup = self.client.post("/api/game/guess", json={"guess": valid_guess})
        self.assertEqual(dup.status_code, 400)
        self.assertIn("already guessed", dup.get_json()["error"])

        state = self.client.get("/api/game/state").get_json()
        self.assertEqual(state["round"]["attempts_remaining"], 6)

    def test_hints_do_not_reveal_secret_and_cap_at_three(self) -> None:
        self.client.get("/")
        self.client.post("/api/game/start")
        secret = self._get_secret_from_db()

        for i in range(3):
            resp = self.client.post("/api/game/hint")
            self.assertEqual(resp.status_code, 200)
            hint_text = resp.get_json()["hint"]
            self.assertTrue(hint_text.startswith(f"Clue {i + 1}:"))
            self.assertNotIn(f"is {secret}.", hint_text)

        fourth = self.client.post("/api/game/hint")
        self.assertEqual(fourth.status_code, 400)

    def test_helper_functions(self) -> None:
        self.assertEqual(calculate_score(1), 100)
        self.assertEqual(calculate_score(7), 40)
        self.assertEqual(calculate_score(8), 0)
        self.assertEqual(parse_guess("42"), (42, None))
        self.assertIsNotNone(parse_guess("42.0")[1])
        self.assertIn("Clue 1:", generate_hint(42, 0, None))


if __name__ == "__main__":
    unittest.main()
