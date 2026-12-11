# Gym Progress Tracker

[![Tests](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml)

Log your gym sets and see whether you're getting stronger. The app estimates your one-rep max from every set, charts it over time, celebrates new personal records, spots plateaus, and suggests what to lift at your next workout.

![The dashboard loads a barbell with the latest record, an exercise page draws its progress chart, and logging a heavier set sets off a record celebration](docs/demo.gif)

Built with Python, Flask and SQLite, plus plain JavaScript and Chart.js. It runs on your own computer, and your data stays there.

## Features

- **Quick logging.** Log several identical sets at once, pick from your recent lifts, and nudge numbers with +/− buttons. The form shows your estimated max as you type and tells you if the set would be a new record before you save it.
- **Pictures for your equipment.** Barbell lifts get an animated barbell showing which plates to load on each side of a 20 kg bar. Dumbbell lifts get a pair of dumbbells sized to the weight. Machines, cables and bodyweight moves go without a picture. A new exercise gets a guess from its name, and you can change it any time.
- **Personal records.** Every workout that beats your best estimated max is marked, and a new record gets a burst of plate-coloured confetti.
- **Advice for your next workout.** After a record, add weight. Fell short? Keep the weight and add a rep. Stuck for three workouts? Lighten the load and build back up.
- **Progress charts.** Estimated max, heaviest set and volume on a true time axis, with hover details and a line marking your best.
- **Dashboard.** Your latest record, weekly streak, workouts this week, total weight lifted, and a board of every lift with a trend line and status.
- **Sample workouts.** One click adds ten weeks of example training, including a dumbbell lift and a machine lift, so you can try everything. One click removes it again, without touching sets you logged yourself.
- **Your data in one file.** Everything is stored in a local SQLite database, and you can export it all as a CSV file.
- **Works for everyone.** Responsive down to phone screens, usable with a keyboard, and calm when your system asks for reduced motion. Checked with the axe accessibility engine and the W3C HTML validator.

## Screenshots

| Dashboard | Exercise page |
| --- | --- |
| ![Dashboard with the latest record on a loaded barbell, training totals, a board of lifts and recent workouts](docs/dashboard.png) | ![Deadlift page with totals, advice to add weight, and a chart of estimated max over ten weeks](docs/exercise.png) |

| Logging a barbell lift | Logging a dumbbell lift |
| --- | --- |
| ![Log form with the plates to load and a new record warning](docs/log.png) | ![Log form with a pair of dumbbells and a new record warning](docs/log-dumbbells.png) |

When a lift stalls, the advice changes:

![Advice to lighten the load after a bench press plateau](docs/plateau.png)

![The dashboard, an exercise chart and the log form on a phone](docs/phone.png)

## Run it on your computer

You need Python 3.9 or newer. Check by running `python3 --version` (Mac or Linux) or `python --version` (Windows) in a terminal. If you don't have it, install it from [python.org](https://www.python.org/downloads/).

**1. Get the code.** Either clone it with Git:

```bash
git clone https://github.com/contactgautamverma0-crypto/gym-progress-tracker.git
cd gym-progress-tracker
```

Or on GitHub choose **Code → Download ZIP**, unzip it, and open a terminal in the unzipped folder.

**2. Install Flask in a virtual environment.**

Mac or Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Windows (PowerShell or Command Prompt):

```bat
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**3. Start the app.**

Mac or Linux:

```bash
python -m gym_tracker
```

Windows:

```bat
.venv\Scripts\python -m gym_tracker
```

**4. Open <http://127.0.0.1:8000> in your browser.** Choose **Add sample workouts** to look around, or **Log a set** to start for real.

To stop the app, press Ctrl+C in the terminal. Next time, you only need step 3. On Mac or Linux, run `source .venv/bin/activate` first.

### Options

```bash
python -m gym_tracker --port 8080      # use a different port
python -m gym_tracker --db my-gym.db   # keep the database in another file
python -m gym_tracker --debug          # reload when the code changes
python -m gym_tracker --help           # list every option
```

Your workouts are saved in `instance/gym.db` inside the project folder, next to a generated `instance/secret_key`. Both are left out of Git. To back up your training, copy that file or use **Export CSV**.

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

There are over 150 tests covering the maths, form validation, the database, every page, CSV export and security, plus a sweep that checks every plate load from 20 kg to 500 kg in 0.25 kg steps.

## How the numbers work

- **Estimated one-rep max** uses the Epley formula: weight × (1 + reps ÷ 30). A single rep counts as the weight itself. A workout's best set is the one with the highest estimate.
- **A personal record** is a workout whose best estimate beats every earlier workout. Your first workout sets the baseline.
- **A plateau** means the best estimate from your last 3 workouts is less than 1% above your best from before them.
- **The trend** is a least-squares line through your last 8 workouts, in kg per week. It needs at least 3 workouts spread over 2 weeks.
- **Weights** for barbell lifts are the total, including the 20 kg bar. For dumbbells, log the weight of one dumbbell.
- **Next-workout advice** starts from the best set of your last workout. After a record, or matching your best, add 2.5 kg (1 kg for lifts under 20 kg, or dumbbells under 10 kg, to match a typical dumbbell rack). On a plateau, drop to about 90%, rounded to a weight you can load. Otherwise keep the weight and add a rep.
- **Plates** are the fewest per side on a 20 kg bar, from 25, 20, 15, 10, 5, 2.5, 1.25, 0.5 and 0.25 kg. The Python and JavaScript versions use the same method, counted in whole quarter-kilograms so rounding can't creep in.
- **The weekly streak** counts Monday-to-Sunday weeks in a row with at least one workout. The current week only breaks it once the week is over.

## How it's built

| Path | What it does |
| --- | --- |
| `gym_tracker/analytics.py` | Estimated max, sessions, records, plateaus, trend, advice and streaks, as plain functions |
| `gym_tracker/plates.py` | The plate calculator |
| `gym_tracker/forms.py` | Checks the log form and explains any problem |
| `gym_tracker/db.py` | SQLite tables and queries |
| `gym_tracker/views.py` | The pages: dashboard, logging, exercise history, deleting, sample workouts, CSV export |
| `gym_tracker/web.py` | Creates the app and sets security headers and error pages |
| `gym_tracker/csrf.py` | Protects every form against cross-site request forgery |
| `gym_tracker/sample_data.py` | The ten weeks of sample workouts |
| `gym_tracker/templates/` | Jinja templates |
| `gym_tracker/static/js/app.js` | Barbell and dumbbell animations, live log preview, toasts, confetti and the delete dialog |
| `gym_tracker/static/js/progress-chart.js` | Chart.js charts with tabs, tooltips and the draw-in animation |
| `gym_tracker/static/css/app.css` | All the styles |
| `tests/` | The pytest suite |

Design decisions:

- **Look.** A dark "rubber gym floor" theme. Plate colours follow the international competition colour code and are used only for plates and celebrations. Status colours always come with an icon and a label.
- **Type.** The Archivo variable font. Its width axis gives condensed numbers and headings from the same family as the body text.
- **Motion.** Movement shows what changed: plates slide on while the number climbs, dumbbells drop onto the floor and grow with the weight, chart lines draw in, and records burst into confetti. If your system asks for reduced motion, everything appears in its final state instead.
- **Security.** Forms carry CSRF tokens. A strict Content Security Policy allows only the app's own scripts. Everything is escaped, the SQL uses parameters, and the CSV export stops names from being run as spreadsheet formulas.
- **Offline.** Chart.js, the font and the icons are bundled, so nothing loads from a CDN.

## Troubleshooting

- **"Address already in use" or "Couldn't start on port 8000".** Another program is using that port. Run `python -m gym_tracker --port 8080` and open <http://127.0.0.1:8080>.
- **`python` isn't found on a Mac.** Use `python3` to create the virtual environment, as in step 2.
- **PowerShell won't run activation scripts.** You don't need them. Use `.venv\Scripts\python` as shown above.
- **The terminal says "This is a development server".** That's expected when you run it on your own computer. The app isn't set up to be put on the public internet as it is.
- **You want to start again with an empty tracker.** Stop the app and delete `instance/gym.db`.

## Ideas for next steps

- Edit a set, and rename or merge exercises.
- Import workouts from a CSV file.
- Pounds as well as kilograms.
- Track bodyweight.
- Host it online with user accounts.

## Credits

The app bundles [Chart.js](https://www.chartjs.org) (MIT licence), the [Archivo](https://github.com/Omnibus-Type/Archivo) font (SIL Open Font License) and icons from [Lucide](https://lucide.dev) (ISC licence). See [`gym_tracker/static/vendor/LICENSES.md`](gym_tracker/static/vendor/LICENSES.md).
