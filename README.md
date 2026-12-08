# NUMBER GUESSING GAME

An interactive, responsive full-stack **Number Guessing Game** built with **HTML, CSS, JavaScript**, **Python + Flask**, and **SQLite**.

## Project Structure

```
number-guessing-game/
├── app.py                 # Flask application, REST API routes, validation & game logic
├── db.py                  # SQLite database schema and query helpers
├── requirements.txt       # Python package dependencies
├── README.md              # Setup and usage instructions
├── static/
│   ├── css/
│   │   └── style.css      # Responsive purple, blue & white dashboard styling
│   └── js/
│       └── game.js        # Frontend game controller, validation & Web Audio SFX
├── templates/
│   └── index.html         # Semantic HTML5 game dashboard template
└── tests/
    └── test_app.py        # Automated unit and integration tests
```

## Features

- Server-side random number generation (1–100) stored in SQLite (never exposed before a round ends).
- 7-attempt limit per round with a live progress bar, step pips, and guess history.
- Scoring system: 100 points on 1st attempt down to 40 points on 7th attempt, 0 points on loss.
- Unlimited rounds with persistent Total Score, Rounds Played, Rounds Won, Rounds Lost, and Current Round tracking.
- Progressive non-spoiling Hint system (up to 3 clues per round).
- Strict client-side and server-side validation (empty input, non-integers, out of 1–100 range, duplicate guesses).
- Web Audio API sound effects for feedback, wins, and game over with Mute/Unmute toggle.
- Full Reset Game action to clear scores and round history.

## How to Run

1. Open a terminal in the project folder (`number-guessing-game`).
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the Flask server:
   ```bash
   python app.py
   ```
4. Open `http://127.0.0.1:5000` in your browser.

## Running Tests

```bash
python -m unittest discover -s tests -v
```
