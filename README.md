# Gym Progress Tracker

[![Tests](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml)

Log your gym sets and see whether you're getting stronger. The app estimates your one-rep max from every set, charts it over time, celebrates new personal records, spots plateaus, and suggests what to lift at your next workout. Everyone signs in with their Google account, can share their progress with the people they train with, and can see how their lifts compare with the averages for their weight and height.

![The dashboard loads a barbell with the latest record, logging a heavier squat sets off a record celebration, then the lifts are compared side by side with a training partner and against the group averages](docs/demo.gif)

Built with Python, Flask and SQLite, plus plain JavaScript and Chart.js. Run it on your own computer, or [put it online for free](#put-it-online-for-your-friends) so your friends can use it from their phones.

## Features

- **Sign in with Google.** No password to make up or forget: Google checks it, along with any sign-in codes, and the tracker never sees them. You choose a username for other people to see, and your email address stays private. Every page shows only your own lifts, and nobody else can see or change them.
- **What to do next, right on the home screen.** It picks the lift that's due, going by how often you usually train it and leaving out what you've already done today, suggests the weight and reps from your last workout, and logs it in one tap. Beside it: today's calories left and your protein, carbs and fat, with a button to scan your meal.
- **Made for your phone.** A tab bar along the bottom with a big Log button in the middle, +/− buttons big enough for gym hands, and your last time and best on a lift right under it as you log. The colours are near-black with lime for anything you can tap, so it's easy to read under gym lights.
- **Sharing and comparing.** Share your progress with someone by entering their username. They see your profile, with your badges and every personal record you've set, and your lifts next to theirs: who's ahead on each lift, your training totals side by side, and both progress lines on one chart. **Your profile** in the account menu shows you what they see. Sharing works one way, and you can stop at any time.
- **Averages for people your size.** Add your bodyweight and height, and each lift shows the average best of people within 5 kg of your bodyweight, of people in your height class (3-inch bands such as 5′7″–5′9″), and of everyone.
- **Quick logging.** Log several identical sets at once, pick from your recent lifts, and nudge numbers with +/− buttons. The form shows your estimated max as you type and tells you if the set would be a new record before you save it.
- **Pictures for your equipment.** Barbell lifts get an animated barbell showing which plates to load on each side of a 20 kg bar. Dumbbell lifts get a pair of dumbbells sized to the weight. Machines, cables and bodyweight moves go without a picture.
- **Personal records.** Every workout that beats your best estimated max is marked, and a new record gets a burst of plate-coloured confetti.
- **AI coach.** Ask questions about your own training, like "Plan my next workout" or "Why is my bench stuck?", and get answers from Claude based on your logged lifts, records and plateaus. Only your lifts are sent, never your name, email, bodyweight or height. It's optional: [turn it on](#turn-on-the-ai-coach) with an Anthropic API key.
- **Day streaks.** A flame in the top bar counts how many days in a row you've kept training. Rest days are fine: up to two in a row, so a Monday, Wednesday, Friday routine keeps it going. The dashboard shows this week's workouts and how far you are from the next milestone, warns you on the last day you can train before the streak ends, and a toast cheers each day it grows. The streak page has your best streak, milestones from 3 to 365 days and a calendar of the last 18 weeks.
- **Badges.** 46 badges to earn, each drawn as a medal. Its shape and emblem show what it's for: a coin for workouts logged, a flame on a hexagon for day streaks, a rosette for records, a bumper plate for plate milestones, a shield for bodyweight lifts and a tile for tonnes lifted. Its metal shows how hard it is: bronze, silver, gold, then elite, in lime. Earn them for showing up (workouts logged, weekly streaks and day streaks), for records (including breaking a plateau), for plate milestones like a two-plate squat, for lifting a multiple of your bodyweight like a double-bodyweight deadlift, and for total tonnes lifted. Locked medals are dark steel and fill up as you get closer, a new badge gets a toast with its medal and confetti, and the dashboard and Progress page show the next ones to chase. The people you share with see your badges on your profile, apart from bodyweight badges, which only you see.
- **Workout photos, like Strava.** Take or pick a photo and the app puts the workout on it: the date, what you trained, how long, total lifted, sets, your streak and any personal records, with the app's mark in the corner. Pick a style (stats along the bottom, one big number, or a card in the corner) and a shape (4:5 for posts, 9:16 for stories, or square), then save it or share it straight from your phone. The time comes from when you logged your first and last set, and you can change it. Your photo never leaves your phone.
- **Exercise library.** 58 of the most common gym exercises, including flat, incline and decline presses and flies, and 20 on machines like the pec deck, hack squat and seated leg curl, each with pictures of a model at the start and finish that play like a short animation, three steps, a tip, and diagrams of the muscles it trains. Cable exercises show the cable column and pulley, machine exercises the machine, and bench exercises the bench. Search, filter by body part or equipment, or tap a muscle to see everything that trains it. Exercises you log link to their guide, and the log form suggests them with the right equipment picked.
- **Food log.** Log what you eat by searching 13,884 foods from USDA's nutrition database, from a banana to a Big Mac, with everyday gym foods first. Australian words work too, like yoghurt, prawns and capsicum. Pick a portion like "1 medium (118 g)" or type grams, and see calories, protein, carbs, fat, fibre and 21 vitamins and minerals with their % of the daily value, updating as you change the amount. Each day shows your totals against the calorie and macro targets you set, meal by meal, with a protein suggestion from your bodyweight.
- **Food scanner, with a model you train yourself.** Take a photo of your meal and the app tells you the foods it can see, like rice, chicken and broccoli, even several on one plate, and which dish it looks like, with how sure it is. Add each food, and you come back to the results for the next. The model is EfficientNet-B0 with two heads, fine-tuned on Food-101's 101 dishes and FoodSeg103's 103 everyday foods, and it runs right on your phone with ONNX Runtime Web, so photos are never uploaded and there's no API to pay for. You confirm the food and the portion before anything is logged. The model in this repo names the dish right 87.7% of the time on Food-101's 25,250 test photos, and has it in its top 5 97.7% of the time. Train your own free on Google Colab: see [ml/README.md](ml/README.md).
- **Install it as an app.** Add it to your home screen on iPhone, Android or a computer, and it opens full screen with its own icon and shortcuts to log a set or scan food. It caches its own files so pages open fast, and shows a friendly page if you're offline. **Get the app** in the account menu shows how. The app and the website are the same thing, so they're always in sync.
- **Advice for your next workout.** After a record, add weight. Fell short? Keep the weight and add a rep. Stuck for three workouts? Lighten the load and build back up.
- **Progress charts.** Estimated max, heaviest set and volume on a true time axis, with hover details and a line marking your best. The **Progress** page puts any lift's chart, how much its estimated max has gone up in the last 3 months, your personal records on every lift, newest first, and the badges you're closest to in one place.
- **Sample workouts and demo lifters.** One click adds ten weeks of example training to your account, so you can try the charts. One command adds twelve demo lifters, so you can try sharing and averages without making several accounts.
- **Your data in one file.** Everything is stored in one SQLite database, and you can export your own sets as a CSV file.
- **Works for everyone.** Responsive down to phone screens, usable with a keyboard, and calm when your system asks for reduced motion. Checked with the axe accessibility engine and the W3C HTML validator.

## Screenshots

| Home | Exercise page |
| --- | --- |
| ![The home screen: next up is a back squat at 117.5 kg for 5 with a Log this set button, food today with 1,436 kcal left and macro bars, and a 68-day streak](docs/dashboard.png) | ![Deadlift page with totals, advice to add weight, and a chart of estimated max over ten weeks](docs/exercise.png) |

| Comparing with a training partner | Averages for your weight and height class |
| --- | --- |
| ![You and demo-alex: training totals side by side and a pair of bars for each lift you both do](docs/compare.png) | ![Each lift with bars for the average of your weight class, your height class and everyone, and a line marking your best](docs/averages.png) |

| Exercise library | An exercise guide |
| --- | --- |
| ![The exercise library: search, body part and equipment filters, a row of muscle diagrams to tap, and exercise cards with pictures](docs/library.png) | ![The lat pulldown guide: a picture of the start position with play, start and finish buttons, three numbered steps and a tip](docs/guide.png) |

The food log, adding a food, and the day's nutrients and targets, on a phone:

![The food log with 1,164 of 2,600 kcal, 1,436 left, and protein, carbs and fat tiles; adding a cooked chicken breast with live totals; and the day's nutrients with daily value bars](docs/food.png)

| Your streak |
| --- |
| ![The streak page: a 68-day streak with a flame, best and weekly streaks, ticked milestones, streak badges and a calendar of the last 18 weeks](docs/streak.png) |

Both progress lines on one chart:

![Back squat progress for you and a training partner on one timeline, with a tooltip on one workout](docs/compare-chart.png)

| Logging a barbell lift | Logging a dumbbell lift |
| --- | --- |
| ![Log form with the plates to load and a new record warning](docs/log.png) | ![Log form with a pair of dumbbells and a new record warning](docs/log-dumbbells.png) |

Badges for showing up, beating your best and strength milestones, with the closest ones to unlock:

![The badges page: 20 of 46 earned, counted as bronze, silver, gold and elite medals; the latest is a gold 100 tonnes medal; and three locked shield medals for bodyweight lifts show how many kilograms are left](docs/badges.png)

A workout on a photo, in each of the three styles:

![The same gym photo three ways: stats along the bottom with time, total lifted, sets and streak and two lime record pills; 4,018 kg lifted as one big number; and a small stats card in the corner](docs/photo.png)

When a lift stalls, the advice changes:

![Advice to lighten the load after a bench press plateau](docs/plateau.png)

| Logging in | Choosing a username the first time |
| --- | --- |
| ![Log in page with a Continue with Google button, a note on what Google shares, and a loaded barbell](docs/login.png) | ![Welcome page showing the Google address, a suggested username and a Create account button](docs/welcome.png) |

![On a phone: the home screen with what's next and food today, the Progress page with a deadlift chart, and the badges page, each with the tab bar along the bottom](docs/phone.png)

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

### Turn on the AI coach

The **AI coach** page sends your question and a summary of your lifts to Claude, Anthropic's AI, and shows the answer. It needs an API key:

1. Make an account at [console.anthropic.com](https://console.anthropic.com), add some credit under **Billing**, and create a key under **API keys**. Each question costs about a cent.
2. Start the tracker with the key.

   Mac or Linux:

   ```bash
   ANTHROPIC_API_KEY=your-key python -m gym_tracker
   ```

   Windows (PowerShell):

   ```powershell
   $env:ANTHROPIC_API_KEY = "your-key"
   .venv\Scripts\python -m gym_tracker
   ```

Without a key, the AI coach page explains how to turn it on and everything else works as before. Each account can ask 20 questions a day, so friends on your site can't run up your bill. To change that, edit `DAILY_LIMIT` in `gym_tracker/ai_coach.py`. To use a different Claude model, set `ANTHROPIC_MODEL` as well.

Keep the key out of Git: never paste it into a file you commit.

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

   To turn on the [AI coach](#turn-on-the-ai-coach), add these two lines above `from gym_tracker.web import create_app`, with your key. This file stays on PythonAnywhere, so the key never goes to GitHub. Free accounts can reach Anthropic's API.

   ```python
   import os

   os.environ["ANTHROPIC_API_KEY"] = "your-key"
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
- **The day streak** is a run of workouts with no more than two rest days in a row between them. It counts every day from the run's first workout to its latest, rest days included. Rest days after your latest workout count once you train again; rest a third day and the streak ends. Logging a missed workout with its real date fills the gap.
- **The weekly streak** counts Monday-to-Sunday weeks in a row with at least one workout. The current week only breaks it once the week is over.
- **Badges** are worked out from your logged sets every time the page loads, so workouts from before badges existed count, and deleting a set takes back any badge it earned. The date shown is the day you first reached it.
- **Strength badges** count barbell lifts recognised by name (squat, bench press, deadlift and overhead press), using the heaviest weight lifted for at least one rep, bar included, never the estimated max. Easier variations don't count: Romanian, stiff-leg and trap bar deadlifts, goblet, hack and split squats, decline bench and push press. Plate badges count 20 kg plates on each side of a 20 kg bar, so one plate is 60 kg, two is 100 kg, three is 140 kg and so on. Bodyweight badges use the bodyweight on your account page.
- **Day streak badges** (7, 30, 100 and 365 days) need a day streak that long at any point. **Weekly streak badges** need that many Monday-to-Sunday weeks in a row with a workout, at any point. **Plateau breaker** needs a record on a lift that was on a plateau just before it.
- **Food numbers** are USDA's values per 100 g, scaled to the grams you ate. Each entry keeps its own numbers, so a later database update never changes your history. Day totals add up the foods that list a nutrient, and the page says when some don't. Daily values are the US FDA's for adults. Portions are USDA's household measures, like "1 medium (118 g)", which is where the grams come from.
- **The food scanner** lists every food it's at least 30% sure is on the plate, and its top 3 dishes with their probability, putting whichever it's surer of first. Below 35% for the top dish it says it isn't sure. Garnishes like garlic and spring onion are never listed. Each dish maps to one USDA food; where USDA has no exact match, like panna cotta or takoyaki, the app uses the closest and says so.
- **Comparisons and averages** use each person's best estimated max. Lifts are matched by name, whatever the capitals and spacing, and by equipment, so dumbbell curls are never mixed with barbell curls.
- **Your weight class** is everyone whose bodyweight is within 5 kg of yours, either way. **Your height class** is a 3-inch band lined up so 5′7″–5′9″ is one of them; the others are 5′4″–5′6″, 5′10″–6′0″ and so on.
- **Averages leave you out** and only appear once at least 2 other people are in them, so nobody's own numbers can be picked out. Sample workouts never count, and anyone can turn off "Count my lifts in other people's averages" on their account page.

## How it's built

| Path | What it does |
| --- | --- |
| `gym_tracker/analytics.py` | Estimated max, sessions, records, plateaus, trend, advice and streaks, as plain functions |
| `gym_tracker/streaks.py` | Day streaks: runs of workouts, where the streak stands today, milestones and the calendar, as plain functions |
| `gym_tracker/compare.py` | Weight and height classes, group averages and matching lifts between two people, as plain functions |
| `gym_tracker/google_auth.py` | Google sign-in with OpenID Connect: the settings, the trip to Google and back, and checking what Google sends |
| `gym_tracker/auth.py` | Username rules, and the password checks used when moving an account from before Google sign-in |
| `gym_tracker/plates.py` | The plate calculator |
| `gym_tracker/forms.py` | Checks the log and profile forms and explains any problem |
| `gym_tracker/db.py` | SQLite tables, queries and upgrades from older databases. Every workout query takes an account id |
| `gym_tracker/lifts.py` | Loads an account's lifts with their stats, totals and record history |
| `gym_tracker/accounts.py` | Logging in and out, choosing a username, moving old accounts, the account page, and who is logged in |
| `gym_tracker/views.py` | The workout pages: the home screen and what's next, logging, the progress page, workout photos, exercise history, deleting, sample workouts, CSV export |
| `gym_tracker/social.py` | Sharing, profiles, the comparison page and averages |
| `gym_tracker/exercise_library.py` | The exercise guides: names and other names they go by, muscles, steps and pictures, plus search and filters |
| `gym_tracker/library.py` | The exercise library pages |
| `gym_tracker/badges.py` | The badge catalogue, each badge's medal, and when each badge was earned, as plain functions |
| `gym_tracker/foods.py` | The nutrition database: looking up foods, portions and nutrients, and search with everyday foods first |
| `gym_tracker/food_data.py` | The nutrients and their daily values, the everyday foods, and what each label the food model predicts means |
| `gym_tracker/nutrition.py` | The food log pages: each day, search, adding a food, targets, and the scanner page |
| `gym_tracker/pwa.py` | Makes the site installable: the manifest, service worker and offline page, and serves the scanner's engine and model |
| `gym_tracker/data/foods.sqlite` | 13,884 foods from USDA's SR28 and FNDDS 2019-2020 databases, built by `tools/build_food_db.py` |
| `gym_tracker/static/js/food-scan.js` | The food scanner: prepares the photo, runs the model with ONNX Runtime Web and shows the top guesses |
| `ml/train_food_model.py` | Trains the two-headed food model on Food-101 and FoodSeg103 and exports it to ONNX, with a Colab notebook beside it |
| `gym_tracker/ai_coach.py` | The AI coach: a text summary of your lifts, the request to Claude, and the daily question limit |
| `gym_tracker/demo_people.py` | The demo lifters |
| `gym_tracker/web.py` | Creates the app and sets security headers and error pages |
| `gym_tracker/csrf.py` | Protects every form against cross-site request forgery |
| `gym_tracker/sample_data.py` | The ten weeks of sample workouts |
| `gym_tracker/templates/` | Jinja templates |
| `gym_tracker/static/js/app.js` | Barbell and dumbbell animations, live log preview, account menu, toasts, confetti and the confirm dialog |
| `gym_tracker/static/js/progress-chart.js` | Chart.js charts with tabs, tooltips and the draw-in animation |
| `gym_tracker/static/js/race-chart.js` | The side-by-side chart on the comparison page |
| `gym_tracker/static/js/workout-photo.js` | Workout photos: draws the stats on your photo on a canvas, then saves or shares it, all in the browser |
| `gym_tracker/static/css/app.css` | All the styles |
| `tests/` | The pytest suite |

Design decisions:

- **Look.** A dark "rubber gym floor" theme. Plate colours follow the international competition colour code and are used only for plates, avatars, badges and celebrations. Status colours always come with an icon and a label.
- **Type.** The Archivo variable font. Its width axis gives condensed numbers and headings from the same family as the body text.
- **Motion.** Movement shows what changed: plates slide on while the number climbs, dumbbells drop onto the floor, two avatars roll in like plates before a comparison, bars grow to their values, chart lines draw in, and records burst into confetti. If your system asks for reduced motion, everything appears in its final state instead.
- **Accounts and privacy.** Every workout query is scoped to one account, so a page can't show someone else's lifts by accident, and a link to another person's exercise just says "Page not found". You only see someone's progress if they share it with you. Email addresses are only ever shown to their owner, and suggested usernames come from your first name, never your address. Bodyweight and height are never shown to anyone, so profiles leave out bodyweight badges, which would give away a bound on your bodyweight next to your heaviest lifts. Averages need at least 2 other people.
- **Google sign-in.** The server-side OpenID Connect flow, written out in `google_auth.py` with no sign-in library, so every check can be read and tested. Each trip to Google carries a random state, a nonce and a PKCE challenge, kept in the signed session cookie. The code is swapped for an ID token directly with Google over HTTPS using the client secret, which Google's guide says makes the token trustworthy without checking its signature. Its issuer, audience, expiry and nonce are still checked, and people are recognised by Google's account id, which never changes, rather than their email address, which can. The tracker asks only for your name and email.
- **Security.** Logging in starts a fresh session, and **Log out everywhere else** ends every other one. The login page only ever sends you back to a page on this site. Online, cookies only travel over HTTPS and the site sends HSTS. Forms carry CSRF tokens. A strict Content Security Policy allows only the app's own scripts. Everything is escaped, the SQL uses parameters, and the CSV export stops names from being run as spreadsheet formulas. The username-only sign-in is switched on only by `python -m gym_tracker` listening on this computer's own address, and then pages are only served to addresses that mean this computer, so another website can't reach them through a look-alike domain. Moving an old account checks its password hash (PBKDF2-SHA256, 600,000 rounds) with a limit of five wrong tries in 15 minutes.
- **AI coach.** The server calls Claude, not your browser, so the API key never reaches a web page and the Content Security Policy stays strict. Nothing is sent until you ask a question, and then only your own lifts: the summary has no username, email, bodyweight or height. Answers are shown as plain text, never as HTML.
- **Offline.** Chart.js, the font and the icons are bundled, so nothing loads from a CDN. Only the AI coach uses the internet, when you ask it something.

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

The app bundles [Chart.js](https://www.chartjs.org) (MIT licence), the [Archivo](https://github.com/Omnibus-Type/Archivo) font (SIL Open Font License), icons from [Lucide](https://lucide.dev) (ISC licence) and [ONNX Runtime Web](https://onnxruntime.ai) (MIT licence). See [`gym_tracker/static/vendor/LICENSES.md`](gym_tracker/static/vendor/LICENSES.md).

Exercise data by [RepDB](https://repdb.co): the exercise pictures and muscle diagrams in `gym_tracker/static/exercises` come from RepDB's free tier, which allows them inside an app with a visible credit. The library and every guide link to RepDB. The licence doesn't allow republishing the pictures as a dataset; see [`gym_tracker/static/exercises/CREDITS.md`](gym_tracker/static/exercises/CREDITS.md). The guides' text is the app's own.

Nutrition data from the U.S. Department of Agriculture: [SR28](https://www.ars.usda.gov/northeast-area/beltsville-md-bhnrc/beltsville-human-nutrition-research-center/methods-and-application-of-food-composition-laboratory/mafcl-site-pages/sr11-sr28/) and [FNDDS 2019-2020](https://fdc.nal.usda.gov) via FoodData Central, which are in the public domain. `tools/build_food_db.py` rebuilds `gym_tracker/data/foods.sqlite` from USDA's files.

The food model is trained on [Food-101](https://data.vision.ee.ethz.ch/cvl/datasets_extra/food-101/) (Bossard, Guillaumin and Van Gool, "Food-101: Mining Discriminative Components with Random Forests", ECCV 2014) and [FoodSeg103](https://xiongweiwu.github.io/foodseg103.html) (Wu, Fu, Liu, Lim, Hoi and Sun, "A Large-Scale Benchmark for Food Image Segmentation", ACM Multimedia 2021), which is released under the Apache 2.0 licence. Food-101's photos belong to their original owners, so check its terms before using a model trained on it commercially.
