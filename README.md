# gym-progress-tracker

Log gym sets (exercise, date, weight, reps) and chart your strength over time. The app estimates your one-rep max for each session and flags when progress has stalled, so you know when it's time to add weight.

## Features

- Log sets with validation (positive weights, at least one rep, valid dates).
- Exercise names are normalised, so `Back Squat` and `back  squat` are the same exercise.
- Estimated one-rep max per session using the Epley formula: `weight × (1 + reps / 30)`.
- A line chart of estimated 1RM over time.
- A plateau alert when the best estimate hasn't improved by at least 1% over the last 3 sessions.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
python -m gym_tracker
```

Then open http://127.0.0.1:5000. Data is stored in `gym.db` in the project folder. Set `GYM_DB` to use a different file.

Optional environment variables:

- `GYM_DB`: path to the SQLite database (default `gym.db`).
- `SECRET_KEY`: set this to a random value outside development.
- `FLASK_DEBUG=1`: enable debug mode.

## Test

```bash
python -m pytest
```

## How it works

| Module | Purpose |
| --- | --- |
| `gym_tracker/analytics.py` | Estimated 1RM, best-per-session, plateau detection |
| `gym_tracker/db.py` | SQLite storage and validation |
| `gym_tracker/web.py` | Flask routes |
| `gym_tracker/templates/` | HTML pages and Chart.js chart |

## Ideas for next steps

- Per-exercise targets and weekly volume totals.
- CSV import and export.
- Charts for rep ranges, not just estimated 1RM.
