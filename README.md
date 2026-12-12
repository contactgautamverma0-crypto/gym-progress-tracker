# Gym Progress Tracker

[![Tests](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml)

Log your gym sets and see whether you're getting stronger. The app estimates your one-rep max from every set, charts it over time, celebrates new personal records, spots plateaus, and suggests what to lift at your next workout. Everyone signs in with their Google account, can share their progress with the people they train with, and can see how their lifts compare with the averages for their weight and height.

![The dashboard loads a barbell with the latest record, logging a heavier squat sets off a record celebration, then the lifts are compared side by side with a training partner and against the group averages](docs/demo.gif)

Built with Python, Flask and SQLite, plus plain JavaScript and Chart.js. Run it on your own computer, or [put it online for free](#put-it-online-for-your-friends) so your friends can use it from their phones.

## Features

- **Sign in with Google.** No password to make up or forget: Google checks it, along with any sign-in codes, and the tracker never sees them. You choose a username for other people to see, and your email address stays private. Every page shows only your own lifts, and nobody else can see or change them.
- **Sharing and comparing.** Share your progress with someone by entering their username. They see your lifts next to theirs: who's ahead on each lift, your training totals side by side, and both progress lines on one chart. Sharing works one way, and you can stop at any time.
- **Averages for people your size.** Add your bodyweight and height, and each lift shows the average best of people within 5 kg of your bodyweight, of people in your height class (3-inch bands such as 5′7″–5′9″), and of everyone.
- **Quick logging.** Log several identical sets at once, pick from your recent lifts, and nudge numbers with +/− buttons. The form shows your estimated max as you type and tells you if the set would be a new record before you save it.
- **Pictures for your equipment.** Barbell lifts get an animated barbell showing which plates to load on each side of a 20 kg bar. Dumbbell lifts get a pair of dumbbells sized to the weight. Machines, cables and bodyweight moves go without a picture.
- **Personal records.** Every workout that beats your best estimated max is marked, and a new record gets a burst of plate-coloured confetti.
- **Advice for your next workout.** After a record, add weight. Fell short? Keep the weight and add a rep. Stuck for three workouts? Lighten the load and build back up.
- **Progress charts.** Estimated max, heaviest set and volume on a true time axis, with hover details and a line marking your best.
- **Sample workouts and demo lifters.** One click adds ten weeks of example training to your account, so you can try the charts. One command adds twelve demo lifters, so you can try sharing and averages without making several accounts.
- **Your data in one file.** Everything is stored in one SQLite database, and you can export your own sets as a CSV file.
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

| Logging in | Choosing a username the first time |
| --- | --- |
| ![Log in page with a Continue with Google button, a note on what Google shares, and a loaded barbell](docs/login.png) | ![Welcome page showing the Google address, a suggested username and a Create account button](docs/welcome.png) |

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

**4. Open <http://127.0.0.1:8000> in your browser and type a username.** Until Google sign-in is set up, the tracker lets you in with just a username, and only on this computer. Then choose **Add sample workouts** to look around, or **Log a set** to start for real.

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

### Options

```bash
python -m gym_tracker --port 8080                  # use a different port
python -m gym_tracker --db my-gym.db               # keep the database in another file
python -m gym_tracker --debug                      # reload when the code changes
python -m gym_tracker --setup-google               # save the Google sign-in details (see below)
python -m gym_tracker --add-demo-people            # add the demo lifters
python -m gym_tracker --remove-demo-people         # remove them again
python -m gym_tracker --reset-password USERNAME    # for an account from before Google sign-in (see Upgrading)
python -m gym_tracker --help                       # list every option
```

Your workouts are saved in `instance/gym.db` inside the project folder, next to a generated `instance/secret_key` and, once you set it up, `instance/google.json`. All three are left out of Git. To back up everything, copy `gym.db`. Each person can also use **Export CSV** in their account menu.

### Upgrading from an earlier version

Nothing is lost. The database upgrades itself the first time the new version opens it.

- **Accounts with a password (version 3).** The first time you sign in with Google, open **Already have an account from before Google sign-in?** on the welcome page and enter your old username and password once. Your Google account signs in to it from then on, with all its workouts, and the password stops working. Forgotten it? Run `python -m gym_tracker --reset-password your-username` first. On your own computer without Google, just type your old username.
- **Workouts from before accounts (version 2 or older).** The first account made takes them over. The login page says when that's going to happen.

## Put it online for your friends

This puts the tracker on the internet at an address like `https://yourname.pythonanywhere.com`, free, with HTTPS. Your friends open the link on any phone or computer and press **Continue with Google**. Anyone with a Google account can make an account, but they only see someone's progress if that person shares it with them.

It takes about 20 minutes and two free accounts: Google Cloud, so the tracker can offer Google sign-in, and [PythonAnywhere](https://www.pythonanywhere.com), which runs it. Neither needs a credit card. In the steps below, replace `yourname` with your PythonAnywhere username.

### 1. Create a PythonAnywhere account

Sign up for a free **Beginner** account at [pythonanywhere.com](https://www.pythonanywhere.com). The username you pick becomes your website's address, so choose it first: `yourname.pythonanywhere.com`.

### 2. Get a Google sign-in client

1. Go to [console.cloud.google.com](https://console.cloud.google.com) and sign in with your Google account. Create a project, called something like **Gym Progress Tracker**.
2. Search for **Google Auth Platform** at the top and open it. Press **Get started**, then fill in:
   - **App name:** Gym Progress Tracker
   - **User support email:** your email address
   - **Audience:** External
   - **Contact information:** your email address

   Agree to the policy and press **Create**.
3. Open **Clients**, press **Create client** and choose **Web application**. Under **Authorized redirect URIs**, press **Add URI** and enter exactly:

   ```text
   https://yourname.pythonanywhere.com/login/google/callback
   ```

   Press **Create**.
4. Google shows the **Client ID** and **Client secret**. Copy both somewhere safe now: Google only shows the secret once. Never put it on GitHub. (If you download the JSON file, keep it out of the project folder.)
5. Open **Audience** and press **Publish app**. The tracker only asks Google for people's name and email address, so Google doesn't need to review it. Until it's published, people see a warning that the app is still being tested.

### 3. Install the tracker on PythonAnywhere

On PythonAnywhere, open **Consoles** and start a **Bash** console. Run these one at a time:

```bash
git clone https://github.com/contactgautamverma0-crypto/gym-progress-tracker.git
cd gym-progress-tracker
python3.13 -m venv ~/gym-venv
~/gym-venv/bin/pip install -r requirements.txt
~/gym-venv/bin/python -m gym_tracker --setup-google
```

The last command asks for the client ID, then the client secret (it doesn't show as you type or paste), then the website's address: enter `https://yourname.pythonanywhere.com`. It saves them in `instance/google.json`, which only your account can read.

If `python3.13` isn't found, use the newest version the **Web** tab offers in the next step, like `python3.12`, in both places.

### 4. Create the website

1. Open the **Web** tab and press **Add a new web app**. Press **Next**, choose **Manual configuration** (not Flask), choose **Python 3.13**, and press **Next**.
2. Further down the **Web** tab, set:
   - **Source code:** `/home/yourname/gym-progress-tracker`
   - **Virtualenv:** `/home/yourname/gym-venv`
3. Click the link next to **WSGI configuration file**. Delete everything in it, paste this, change `yourname`, and press **Save**:

   ```python
   import sys

   project = "/home/yourname/gym-progress-tracker"
   if project not in sys.path:
       sys.path.insert(0, project)

   from gym_tracker.web import create_app

   application = create_app()
   ```

4. Back on the **Web** tab, under **Security**, turn on **Force HTTPS**.
5. Press the green **Reload** button at the top.

Open `https://yourname.pythonanywhere.com`, press **Continue with Google**, and choose your username. Then send your friends the link. Once they've made accounts, share your progress with them on the **Sharing** page.

### Keeping it running

- **Once a month,** log in to PythonAnywhere and press **Run until 1 month from today** on the **Web** tab. Free websites switch off if nobody does, and PythonAnywhere emails you a reminder before that happens.
- **To update it** after new code is pushed to GitHub, run this in a Bash console, then press **Reload** on the **Web** tab:

  ```bash
  cd ~/gym-progress-tracker && git pull && ~/gym-venv/bin/pip install -r requirements.txt
  ```

- **To back it up,** open the **Files** tab, go to `gym-progress-tracker/instance` and download `gym.db`.
- **Demo lifters** count in everyone's averages, so leave them off a site your friends use for real.

### Google sign-in on your own computer

Without Google set up, the tracker on your computer lets you in with just a username, and only from that computer. To use Google there too, create a second client for testing, as Google's policies ask, ideally in a second project. Give it the redirect URI `http://127.0.0.1:8000/login/google/callback`, then run `python -m gym_tracker --setup-google` on your computer and leave the website's address empty.

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

There are over 2,400 tests. They cover the maths, form validation, the database and its upgrades, every page, Google sign-in, keeping each person's lifts and email address private, sharing, comparing, averages, CSV export and the command-line tools, plus a sweep that checks every plate load from 20 kg to 500 kg in 0.25 kg steps. The Google sign-in tests use a fake Google that checks the client secret, the redirect address and the PKCE verifier the way the real one does, and they try forged, replayed, expired and tampered sign-ins. GitHub runs the tests on Linux, Windows and macOS for every push.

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
| `gym_tracker/google_auth.py` | Google sign-in with OpenID Connect: the settings, the trip to Google and back, and checking what Google sends |
| `gym_tracker/auth.py` | Username rules, and the password checks used when moving an account from before Google sign-in |
| `gym_tracker/plates.py` | The plate calculator |
| `gym_tracker/forms.py` | Checks the log and profile forms and explains any problem |
| `gym_tracker/db.py` | SQLite tables, queries and upgrades from older databases. Every workout query takes an account id |
| `gym_tracker/lifts.py` | Loads an account's lifts with their stats and totals |
| `gym_tracker/accounts.py` | Logging in and out, choosing a username, moving old accounts, the account page, and who is logged in |
| `gym_tracker/views.py` | The workout pages: dashboard, logging, exercise history, deleting, sample workouts, CSV export |
| `gym_tracker/social.py` | Sharing, the comparison page and averages |
| `gym_tracker/demo_people.py` | The demo lifters |
| `gym_tracker/web.py` | Creates the app and sets security headers and error pages |
| `gym_tracker/csrf.py` | Protects every form against cross-site request forgery |
| `gym_tracker/sample_data.py` | The ten weeks of sample workouts |
| `gym_tracker/templates/` | Jinja templates |
| `gym_tracker/static/js/app.js` | Barbell and dumbbell animations, live log preview, account menu, toasts, confetti and the confirm dialog |
| `gym_tracker/static/js/progress-chart.js` | Chart.js charts with tabs, tooltips and the draw-in animation |
| `gym_tracker/static/js/race-chart.js` | The side-by-side chart on the comparison page |
| `gym_tracker/static/css/app.css` | All the styles |
| `tests/` | The pytest suite |

Design decisions:

- **Look.** A dark "rubber gym floor" theme. Plate colours follow the international competition colour code and are used only for plates, avatars and celebrations. Status colours always come with an icon and a label.
- **Type.** The Archivo variable font. Its width axis gives condensed numbers and headings from the same family as the body text.
- **Motion.** Movement shows what changed: plates slide on while the number climbs, dumbbells drop onto the floor, two avatars roll in like plates before a comparison, bars grow to their values, chart lines draw in, and records burst into confetti. If your system asks for reduced motion, everything appears in its final state instead.
- **Accounts and privacy.** Every workout query is scoped to one account, so a page can't show someone else's lifts by accident, and a link to another person's exercise just says "Page not found". You only see someone's progress if they share it with you. Email addresses are only ever shown to their owner, and suggested usernames come from your first name, never your address. Bodyweight and height are never shown to anyone, and averages need at least 2 other people.
- **Google sign-in.** The server-side OpenID Connect flow, written out in `google_auth.py` with no sign-in library, so every check can be read and tested. Each trip to Google carries a random state, a nonce and a PKCE challenge, kept in the signed session cookie. The code is swapped for an ID token directly with Google over HTTPS using the client secret, which Google's guide says makes the token trustworthy without checking its signature. Its issuer, audience, expiry and nonce are still checked, and people are recognised by Google's account id, which never changes, rather than their email address, which can. The tracker asks only for your name and email.
- **Security.** Logging in starts a fresh session, and **Log out everywhere else** ends every other one. The login page only ever sends you back to a page on this site. Online, cookies only travel over HTTPS and the site sends HSTS. Forms carry CSRF tokens. A strict Content Security Policy allows only the app's own scripts. Everything is escaped, the SQL uses parameters, and the CSV export stops names from being run as spreadsheet formulas. The username-only sign-in is switched on only by `python -m gym_tracker` listening on this computer's own address, and then pages are only served to addresses that mean this computer, so another website can't reach them through a look-alike domain. Moving an old account checks its password hash (PBKDF2-SHA256, 600,000 rounds) with a limit of five wrong tries in 15 minutes.
- **Offline.** Chart.js, the font and the icons are bundled, so nothing loads from a CDN.

## Troubleshooting

- **"Address already in use" or "Couldn't start on port 8000".** Another program is using that port. Run `python -m gym_tracker --port 8080` and open <http://127.0.0.1:8080>.
- **`python` isn't found on a Mac.** Use `python3` to create the virtual environment, as in step 2.
- **PowerShell won't run activation scripts.** You don't need them. Use `.venv\Scripts\python` as shown above.
- **Google says "Error 400: redirect_uri_mismatch".** The address in **Authorized redirect URIs** must match the tracker's exactly. When the app starts it prints the address it uses, and so does `--setup-google`. Check `https`, your PythonAnywhere username and that there's no slash at the end. Changes in Google Cloud can take a few minutes to work.
- **The login page says Google sign-in isn't set up.** Run `python -m gym_tracker --setup-google` in the project folder (on PythonAnywhere, with `~/gym-venv/bin/python`), then reload the website.
- **The website shows "Something went wrong" or doesn't load.** On PythonAnywhere's **Web** tab, open the **Error log**. The last lines say what failed.
- **Google sign-in on your computer goes to the wrong page.** Open the tracker at <http://127.0.0.1:8000> rather than `localhost`, so the address matches the redirect URI.
- **An old account's password is forgotten.** Run `python -m gym_tracker --reset-password their-username` in the project folder, then move the account to Google sign-in with the new password.
- **The terminal says "This is a development server".** That's expected on your own computer. PythonAnywhere runs the tracker with a proper web server.
- **You want to start again with an empty tracker.** Stop the app and delete `instance/gym.db`. That deletes every account.

## Ideas for next steps

- Edit a set, and rename or merge exercises.
- Import workouts from a CSV file.
- Pounds as well as kilograms, and centimetres for height.
- Track bodyweight over time, and strength relative to bodyweight.
- Share requests that the other person accepts, instead of sharing by username.
- More sign-in choices, such as Apple or Microsoft accounts.

## Credits

The app bundles [Chart.js](https://www.chartjs.org) (MIT licence), the [Archivo](https://github.com/Omnibus-Type/Archivo) font (SIL Open Font License) and icons from [Lucide](https://lucide.dev) (ISC licence). See [`gym_tracker/static/vendor/LICENSES.md`](gym_tracker/static/vendor/LICENSES.md).
