# Gym Progress Tracker

[![Tests](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml)

Log your gym sets and see whether you're getting stronger. The app estimates your one-rep max from every set, charts it over time, celebrates new personal records, spots plateaus, and suggests what to lift at your next workout. Everyone gets their own account, can share their progress with the people they train with, and can see how their lifts compare with the averages for their weight and height.

![The dashboard loads a barbell with the latest record, logging a heavier squat sets off a record celebration, then the lifts are compared side by side with a training partner and against the group averages](docs/demo.gif)

Built with Python, Flask and SQLite, plus plain JavaScript and Chart.js. It runs on your own computer, and your data stays there.

## Features

- **Accounts.** Sign up with a username and password. Every page shows only your own lifts, and nobody else can see or change them.
- **Sharing and comparing.** Share your progress with someone by entering their username. They see your lifts next to theirs: who's ahead on each lift, your training totals side by side, and both progress lines on one chart. Sharing works one way, and you can stop at any time.
- **Averages for people your size.** Add your bodyweight and height, and each lift shows the average best of people within 5 kg of your bodyweight, of people in your height class (3-inch bands such as 5′7″–5′9″), and of everyone.
- **Quick logging.** Log several identical sets at once, pick from your recent lifts, and nudge numbers with +/− buttons. The form shows your estimated max as you type and tells you if the set would be a new record before you save it.
- **Pictures for your equipment.** Barbell lifts get an animated barbell showing which plates to load on each side of a 20 kg bar. Dumbbell lifts get a pair of dumbbells sized to the weight. Machines, cables and bodyweight moves go without a picture.
- **Personal records.** Every workout that beats your best estimated max is marked, and a new record gets a burst of plate-coloured confetti.
- **Advice for your next workout.** After a record, add weight. Fell short? Keep the weight and add a rep. Stuck for three workouts? Lighten the load and build back up.
- **Progress charts.** Estimated max, heaviest set and volume on a true time axis, with hover details and a line marking your best.
- **Sample workouts and demo lifters.** One click adds ten weeks of example training to your account, so you can try the charts. One command adds twelve demo lifters, so you can try sharing and averages without making several accounts.
- **Your data in one file.** Everything is stored in a local SQLite database, and you can export your own sets as a CSV file.
- **Works for everyone.** Responsive down to phone screens, usable with a keyboard, and calm when your system asks for reduced motion. Checked with the axe accessibility engine and the W3C HTML validator.

## Screenshots

| Dashboard | Exercise page |
| --- | --- |
| ![Dashboard with the latest record on a loaded barbell, training totals, a board of lifts and recent workouts](docs/dashboard.png) | ![Deadlift page with totals, advice to add weight, and a chart of estimated max over ten weeks](docs/exercise.png) |

| Comparing with a training partner | Averages for your weight and height class |
| --- | --- |
| ![You and demo-alex: training totals side by side and a pair of bars for each lift you both do](docs/compare.png) | ![Each lift with bars for the average of your weight class, your height class and everyone, and a line marking your best](docs/averages.png) |

Both progress lines on one chart:

![Back squat progress for you and a training partner on one timeline, with a tooltip on one workout](docs/compare-chart.png)

| Logging a barbell lift | Logging a dumbbell lift |
| --- | --- |
| ![Log form with the plates to load and a new record warning](docs/log.png) | ![Log form with a pair of dumbbells and a new record warning](docs/log-dumbbells.png) |

When a lift stalls, the advice changes:

![Advice to lighten the load after a bench press plateau](docs/plateau.png)

On the sign-up page, the bar loads up as your password gets longer:

![Sign-up form next to a barbell with a plate on each side](docs/signup.png)

![The dashboard, a comparison and the averages on a phone](docs/phone.png)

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

**4. Open <http://127.0.0.1:8000> in your browser and create your account.** Then choose **Add sample workouts** to look around, or **Log a set** to start for real.

To stop the app, press Ctrl+C in the terminal. Next time, you only need step 3. On Mac or Linux, run `source .venv/bin/activate` first.

### Try sharing and averages on your own

Sharing and averages need other people. To see them working straight away, add the demo lifters by running this in the project folder (the app can keep running):

```bash
python -m gym_tracker --add-demo-people
```

That adds twelve made-up lifters with ten weeks of training each, a range of bodyweights and heights, and a **Demo** label. Nobody can log in as them. They share their progress with every account, including ones you create later, and their lifts count in averages. Open **Sharing** and **Averages** to see them. To remove them and their workouts:

```bash
python -m gym_tracker --remove-demo-people
```

To use it with real people, each person creates an account. Run the app with `--host 0.0.0.0` to let other devices on your home network open it at your computer's address. It uses plain HTTP, so passwords travel unencrypted. Only do this on a network you trust.

### Options

```bash
python -m gym_tracker --port 8080                  # use a different port
python -m gym_tracker --db my-gym.db               # keep the database in another file
python -m gym_tracker --debug                      # reload when the code changes
python -m gym_tracker --reset-password USERNAME    # set a new password for someone who forgot theirs
python -m gym_tracker --add-demo-people            # add the demo lifters
python -m gym_tracker --remove-demo-people         # remove them again
python -m gym_tracker --help                       # list every option
```

Your workouts are saved in `instance/gym.db` inside the project folder, next to a generated `instance/secret_key`. Both are left out of Git. To back up everything, copy that file. Each person can also use **Export CSV** in their account menu.

### Upgrading from an earlier version

If you used the tracker before accounts were added, nothing is lost. The database upgrades itself the first time the new version opens it, and the first account you create takes over all the workouts already there. The sign-up page tells you when that's going to happen.

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

There are over 2,000 tests. They cover the maths, form validation, the database and its upgrades, every page, accounts and login security, keeping each person's lifts private, sharing, comparing, averages, CSV export and the command-line tools, plus a sweep that checks every plate load from 20 kg to 500 kg in 0.25 kg steps. GitHub runs them on Linux, Windows and macOS for every push.

## How the numbers work

- **Estimated one-rep max** uses the Epley formula: weight × (1 + reps ÷ 30). A single rep counts as the weight itself. A workout's best set is the one with the highest estimate.
- **A personal record** is a workout whose best estimate beats every earlier workout. Your first workout sets the baseline.
- **A plateau** means the best estimate from your last 3 workouts is less than 1% above your best from before them.
- **The trend** is a least-squares line through your last 8 workouts, in kg per week. It needs at least 3 workouts spread over 2 weeks.
- **Weights** for barbell lifts are the total, including the 20 kg bar. For dumbbells, log the weight of one dumbbell.
- **Next-workout advice** starts from the best set of your last workout. After a record, or matching your best, add 2.5 kg (1 kg for lifts under 20 kg, or dumbbells under 10 kg, to match a typical dumbbell rack). On a plateau, drop to about 90%, rounded to a weight you can load. Otherwise keep the weight and add a rep.
- **Plates** are the fewest per side on a 20 kg bar, from 25, 20, 15, 10, 5, 2.5, 1.25, 0.5 and 0.25 kg. The Python and JavaScript versions use the same method, counted in whole quarter-kilograms so rounding can't creep in.
- **The weekly streak** counts Monday-to-Sunday weeks in a row with at least one workout. The current week only breaks it once the week is over.
- **Comparisons and averages** use each person's best estimated max. Lifts are matched by name, whatever the capitals and spacing, and by equipment, so dumbbell curls are never mixed with barbell curls.
- **Your weight class** is everyone whose bodyweight is within 5 kg of yours, either way. **Your height class** is a 3-inch band lined up so 5′7″–5′9″ is one of them; the others are 5′4″–5′6″, 5′10″–6′0″ and so on.
- **Averages leave you out** and only appear once at least 2 other people are in them, so nobody's own numbers can be picked out. Sample workouts never count, and anyone can turn off "Count my lifts in other people's averages" on their account page.

## How it's built

| Path | What it does |
| --- | --- |
| `gym_tracker/analytics.py` | Estimated max, sessions, records, plateaus, trend, advice and streaks, as plain functions |
| `gym_tracker/compare.py` | Weight and height classes, group averages and matching lifts between two people, as plain functions |
| `gym_tracker/auth.py` | Username and password rules, password hashing and the wrong-password limit, as plain functions |
| `gym_tracker/plates.py` | The plate calculator |
| `gym_tracker/forms.py` | Checks the log and profile forms and explains any problem |
| `gym_tracker/db.py` | SQLite tables, queries and upgrades from older databases. Every workout query takes an account id |
| `gym_tracker/lifts.py` | Loads an account's lifts with their stats and totals |
| `gym_tracker/accounts.py` | Sign up, log in and out, the account page, and who is logged in |
| `gym_tracker/views.py` | The workout pages: dashboard, logging, exercise history, deleting, sample workouts, CSV export |
| `gym_tracker/social.py` | Sharing, the comparison page and averages |
| `gym_tracker/demo_people.py` | The demo lifters |
| `gym_tracker/web.py` | Creates the app and sets security headers and error pages |
| `gym_tracker/csrf.py` | Protects every form against cross-site request forgery |
| `gym_tracker/sample_data.py` | The ten weeks of sample workouts |
| `gym_tracker/templates/` | Jinja templates |
| `gym_tracker/static/js/app.js` | Barbell and dumbbell animations, live log preview, the password-length barbell, account menu, toasts, confetti and the confirm dialog |
| `gym_tracker/static/js/progress-chart.js` | Chart.js charts with tabs, tooltips and the draw-in animation |
| `gym_tracker/static/js/race-chart.js` | The side-by-side chart on the comparison page |
| `gym_tracker/static/css/app.css` | All the styles |
| `tests/` | The pytest suite |

Design decisions:

- **Look.** A dark "rubber gym floor" theme. Plate colours follow the international competition colour code and are used only for plates, avatars and celebrations. Status colours always come with an icon and a label.
- **Type.** The Archivo variable font. Its width axis gives condensed numbers and headings from the same family as the body text.
- **Motion.** Movement shows what changed: plates slide on while the number climbs, dumbbells drop onto the floor, two avatars roll in like plates before a comparison, bars grow to their values, chart lines draw in, and records burst into confetti. If your system asks for reduced motion, everything appears in its final state instead.
- **Accounts and privacy.** Every workout query is scoped to one account, so a page can't show someone else's lifts by accident, and a link to another person's exercise just says "Page not found". You only see someone's progress if they share it with you. Bodyweight and height are never shown to anyone, and averages need at least 2 other people.
- **Security.** Passwords are hashed with PBKDF2-SHA256 at 600,000 rounds, as OWASP recommends, and never stored or shown. Five wrong passwords for a username lock it for 15 minutes, and a wrong username takes as long to check as a wrong password. Logging in starts a fresh session, changing your password logs out every other browser, and the login form only ever sends you back to a page on this site. Forms carry CSRF tokens. A strict Content Security Policy allows only the app's own scripts. Everything is escaped, the SQL uses parameters, and the CSV export stops names from being run as spreadsheet formulas.
- **Offline.** Chart.js, the font and the icons are bundled, so nothing loads from a CDN.

## Troubleshooting

- **"Address already in use" or "Couldn't start on port 8000".** Another program is using that port. Run `python -m gym_tracker --port 8080` and open <http://127.0.0.1:8080>.
- **`python` isn't found on a Mac.** Use `python3` to create the virtual environment, as in step 2.
- **PowerShell won't run activation scripts.** You don't need them. Use `.venv\Scripts\python` as shown above.
- **Someone forgot their password.** Run `python -m gym_tracker --reset-password their-username` in the project folder and type a new one. If you've forgotten the username, run it with any name to see the list of accounts.
- **"Too many wrong passwords".** Wait 15 minutes, or reset the password as above, which also clears the count.
- **The terminal says "This is a development server".** That's expected when you run it on your own computer or home network. The app isn't set up to be put on the public internet as it is.
- **You want to start again with an empty tracker.** Stop the app and delete `instance/gym.db`. That deletes every account.

## Ideas for next steps

- Edit a set, and rename or merge exercises.
- Import workouts from a CSV file.
- Pounds as well as kilograms, and centimetres for height.
- Track bodyweight over time, and strength relative to bodyweight.
- Share requests that the other person accepts, instead of sharing by username.
- Host it online, with HTTPS and a production web server.

## Credits

The app bundles [Chart.js](https://www.chartjs.org) (MIT licence), the [Archivo](https://github.com/Omnibus-Type/Archivo) font (SIL Open Font License) and icons from [Lucide](https://lucide.dev) (ISC licence). See [`gym_tracker/static/vendor/LICENSES.md`](gym_tracker/static/vendor/LICENSES.md).
