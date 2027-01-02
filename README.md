# Spot Me Bro

![Spot Me Bro on three phones: Monday's workout ready to log, a 157.5 kg deadlift on a photo, and the food log](docs/cover.webp)

[![Tests](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/contactgautamverma0-crypto/gym-progress-tracker/actions/workflows/tests.yml)

A gym log that shows you what to lift next, charts whether you're getting stronger, scans your food, and turns workouts and meals into photos worth posting. Sign in with Google, log your sets on your phone, and share your progress with the people you train with.

![On a phone: Home with the next lift, a share card and the muscles trained this week; a workout photo in six styles; a photo of spaghetti carbonara scanned; then finding back exercises by tapping the muscle, and "triceps cable" by typing](docs/demo.webp)

Built with Python, Flask and SQLite, plus plain JavaScript and Chart.js. Run it on your own computer, or [put it online for free](#put-it-online-for-your-friends) so your friends can use it from their phones.

## Features

**On the gym floor**

- **Workout photos.** The app puts your workout on your own photo: the date, what you trained, your heaviest set, how long you trained, your streak and any new records. Pick from nine styles: Clean, Big lift (one record, huge), Movie (a film poster starring your top lift), Receipt (your workout, itemised), Muscles (what you trained, lit up on a body), Cover (a magazine front page), Snapshot (an instant photo with a handwritten note), Manga (your photo as ink and dots, in comic panels) and Ink brush (your photo as an ink wash on paper). Then choose a shape for posts, stories or squares, and send it to Instagram, WhatsApp or anywhere else from your phone's share menu. Your photo never leaves your phone: the picture is made in the browser.
- **One thing at a time.** Home opens on today's workout, with what to lift going by last time. In the workout you see one exercise moving at the top, and a row for each set. Each set you log is ticked off, the rest timer counts between the rows, and it moves on when you've done as many as last time. Leave for now and it shrinks to a small bar, like a song that's playing. Skip what you don't feel like, or finish early, and the day still counts as done.
- **Find an exercise in seconds.** Choose a muscle and your equipment, or type something like "triceps cable" or "db curl". Typos are fine. There are 480 guides, from bench press to Turkish get-up, with pictures of the start and finish, three steps, a tip and the muscles each one trains, and a button on every one to add it to a workout.
- **Everything goes in a workout.** Add any exercise to one of your days, or do something that isn't planned. Warm-ups, drop sets, supersets and several sets at once are one tap away, the plates to load are worked out, and you can log for an earlier day.
- **Warm-ups and supersets.** Mark a set as a warm-up and it stays out of your records, charts and totals. Log two exercises as a superset in one go, and the app remembers they went together.
- **Workouts made for you.** Pick one goal or several, like losing weight and building muscle, say how many days you have and what gear, and get a full week with cardio. If something hurts, exercises that load it are left out, or swapped in a tap.
- **Warm-ups for every workout.** A few minutes for the muscles you're about to train, then lighter sets worked out from your weights.
- **Diet plan.** A week of meals from what you eat (veg, non-veg, eggs, vegan), what you like and avoid, and where you live, with portions sized to your calories and protein. Swap any meal, or log it in a tap.
- **Bring your history.** Import a CSV from Strong, Hevy or any spreadsheet. Exercises are matched to the names used here, you see what was found before anything is saved, and sets you already have are skipped.
- **Quick everything else.** The pages you're likely to open next load in the background, so tabs open straight away even when the server is on the other side of the world. [How that works](#how-its-built).

**Getting stronger**

- **Records and charts.** Every workout that beats your best estimated max is a record, with confetti. Charts show estimated max, heaviest set and volume on a true time axis, and the Progress page shows how far each lift has come in 3 months.
- **Advice.** After a record, add weight. Fell short? Keep the weight and add a rep. Stuck for three workouts? Lighten the load and build back up.
- **Muscles this week.** A body map on Home lights up what the last 7 days trained, brighter for more sets, and names what's still to train, with a link to exercises for it.
- **Day streaks.** A flame counts how many days in a row you've kept training. Rest days are fine: up to three in a row, so a Monday, Wednesday, Friday routine keeps it going.
- **46 badges.** Each is drawn as a medal: a coin for workouts logged, a flame on a hexagon for day streaks, a rosette for records, a bumper plate for plate milestones, a shield for bodyweight lifts like a double-bodyweight deadlift, and a tile for tonnes lifted. The harder the badge, the better the metal: bronze, silver, gold, then elite. Locked ones fill up as you get closer.

**Food**

- **Meal ideas.** 24 example meals with big photos, from shakshuka to satay, that log everything in them in one tap. Narrow them down to high protein, under 400 kcal or veggie. Their numbers are added up from the same foods as the rest of the log.
- **Food log.** The day's calories and macros sit on a photo of what you ate, under a week of rings that fill as you eat. Search 14,106 foods, each with a picture: everything in USDA's nutrition databases, plus 222 dishes they don't have, like butter chicken, laksa and meat pies, worked out from typical recipes. Everyday gym foods come first, and Australian words like yoghurt, prawns and capsicum work. Pick a portion or type grams and see calories, macros and fats, against the targets you set.
- **Food scanner.** Take a photo and the app names the food, from 845 it knows. It runs on your phone, so photos are never uploaded and there's no API to pay for. Two models work together: TinyCLIP matches your photo against a written description of each food, and an EfficientNet-B0 trained for this app on Food-101 has a say on the 101 dishes it knows. On 7,001 test photos the right food was the first guess 58% of the time and in the first five 84% of the time. Tap one part of the photo to scan just that food, and it gets better at the meals you log. How it's built, tested and extended: [ml/README.md](ml/README.md).
- **Barcode scanner.** Point the camera at a packet and its calories and macros are filled in from Open Food Facts. The phone reads the barcode itself, in every browser. Not in the database? Copy the label once and the app remembers it.
- **Meal photos.** Any meal you've logged can go on a photo too, with its calories, protein, carbs and fat, in eight of the same styles. If you scanned it, your photo's already there.

**With other people**

- **Your profile.** Add a picture, and see your streak, records and best badges together. The browser cuts the picture to a small square before sending it, so the file's other details, like where it was taken, never leave your phone. Only you and people you share with can see it.
- **Your picture and banner.** Add a profile picture and a banner behind it, and move and zoom each photo to crop it first.
- **A daily target for your goal.** New accounts are asked for their goal, weight, height, age and activity, and can skip it. The app suggests calories and macros from that, shows how it worked them out, and sets them on the Food page. A target you set yourself is never overwritten. Everything can be changed under Profile.
- **Workouts that fit your cycle.** They can go round every week, or in any number of days from 2 to 14. Every exercise is there under its muscle, with your own and the most common first, and you can filter by equipment, like all the Smith machine presses. Drag workouts to other days, or push everything back a day after missing one.
- **Rest timer.** It starts when you log a set, stays on screen while you change pages, tells you when your rest is up, and saves how long you rested with the next set.
- **Cardio.** Treadmill, incline walks, running, jogging, walking, stairmaster, bikes, elliptical, rowing and jump rope. Each asks for what its machine shows: speed and incline for a treadmill, level and floors for a stairmaster, metres for a rower. The app works out your distance or pace, and remembers the settings for next time. It counts for streaks.
- **Fix any workout.** Tap the pencil on a workout to change its weights, reps, exercises or date, or delete sets. Records, streaks and badges are worked out again.
- **Every page is a swipe away.** Swipe left to go from Home to Exercises, Workout, Food and Profile, and right to go back. The next page moves in under your finger, already loaded. Photos are to the left of Home, or tap the plus at the top left.
- **Line up the photo first.** The camera shows your stats on the picture live, before you take it. Drag them anywhere, and pinch or use the slider to resize them. Each style remembers where you like it.
- **Nothing stays hidden.** Setting up ends with a list of what's easy to miss, and small tips on each page show up to three times, or until you close them.
- **Personal records.** Every lift has a card with its best set and how much it has gone up. Tap it for the chart, each record along the way, and the set to aim for next.
- **Friends.** Your profile shows the score between you and each friend. Add someone by showing them your QR code, scanning theirs in the app, or sending your link, or share one way by entering their username. They see your profile the way you do: your banner and picture, with tabs for your posts, records and badges. A Compare tab puts the two of you head to head: a score, workouts, streaks and badges as bars, every lift you both do with the set that would take the lead, both progress lines on one chart, who trains which muscles, and the last two weeks day by day. Sharing works one way, and you can stop at any time.
- **iPhone and Apple Watch app.** A native SwiftUI app for the same account: today's plan and your whole week, logging and editing workouts with or without a signal, cardio, the food log with meal ideas and daily targets, the food scanner, workout and meal photos in every style with the live camera, badges, streaks and averages, exercise guides and the body-map finder, charts, your profile, friends head to head, stories and posts, Apple Health, a rest timer on the Lock Screen and in the Dynamic Island, widgets, and a watch app with live heart rate. [How to install it](ios/README.md).
- **Notifications.** Home counts what's new: a friend's record, someone who's started sharing with you, reactions and comments, and the last day to keep your streak.
- **Stories and posts.** Put a workout photo in your story for 24 hours, or post it to stay. Friends can react and comment, and only people who share with each other see any of it. After a new record the app asks whether to share it, and nothing is ever posted for you. They're off until you turn them on, for ages 16 and up, and everything can be deleted, reported or blocked.
- **Averages for people your size.** Add your bodyweight and height, and each lift shows the average best of people within 5 kg of your bodyweight, people in your height class, people with the same time lifting, and everyone. It appears once enough people have joined.
- **What people like you usually lift.** Add how long you've been lifting, and the Averages page shows the usual squat, bench press and deadlift for your time, bodyweight and sex, how far you are from it, and what powerlifters your size lift.
- **Sign in with Google.** No password to make up or forget. You choose a username for other people to see, your email address stays private, and nobody can see your lifts unless you share them.

**Everywhere**

- **Install it as an app** on iPhone, Android or a computer. It opens full screen with its own icon, and pages you've just seen open even with no signal.
- **Your data in one file.** Everything is stored in one SQLite database, and you can export your own sets as a CSV file.
- **Works for everyone.** Down to small phones, with just a keyboard, and calm when your system asks for reduced motion. Checked with the axe accessibility engine and the W3C HTML validator.
- **Sample workouts and demo lifters,** so you can look around before you've logged anything.

## Screenshots

A workout in seven of the photo styles, and the sign on the login page. The gym is a 3D scene made for the app; your own photo goes behind the stats.

![Eight pictures: the same workout as a clean overlay, one huge 157.5 kg deadlift record, a film poster called Full Body, a receipt with records highlighted, a body map of the muscles trained, a magazine cover and an instant photo, then a neon sign saying spot me bro above a loaded barbell](docs/photo.webp)

![On a phone: Home, picking a muscle from fifteen, the exercises for chest, and the photo page with its styles along the bottom](docs/phone.webp)

| Home | Making a photo |
| --- | --- |
| ![Home on a computer: next up is a back squat at 117.5 kg for 5, a bright card to share yesterday's workout, food today, a body map of the week, the latest record, weekly volume, the next badge, your lifts and recent workouts](docs/dashboard.webp) | ![The photo page: a black-and-white gym picture with 157.5 kg in huge lime numbers, seven styles to pick from, shapes and colours](docs/photo-page.webp) |

| Finding an exercise | An exercise guide |
| --- | --- |
| ![Fifteen muscles and six kinds of equipment to pick from, with the cable and machine exercises for the back](docs/library.webp) | ![The lat pulldown guide: a picture with play, start and finish buttons, three steps, a tip, and a body map with the lats lit up](docs/guide.webp) |

| A lift's page | Badges |
| --- | --- |
| ![Deadlift page with totals, advice to add weight, and a chart of estimated max over ten weeks](docs/exercise.webp) | ![The badges page: 20 of 46 earned, a gold 100 tonnes medal, and three shield medals for bodyweight lifts with how many kilograms are left](docs/badges.webp) |

Food: the day's log with meal ideas, scanning a photo, and the photo to share:

![The food log with a picture beside each food; a scanned photo of spaghetti carbonara with the five likeliest foods and their calories; and the same photo with the meal's calories on it, ready to share](docs/food.webp)

| Comparing with a training partner | Averages for your weight and height class |
| --- | --- |
| ![demo-alex's profile with the Compare tab open: the score, totals as bars from the middle, and a pair of bars for each lift you both do with the set that would take the lead](docs/compare.webp) | ![Each lift with bars for the average of your weight class, your height class and everyone, and a line marking your best](docs/averages.webp) |

Both progress lines on one chart:

![Deadlift progress for you and a training partner on one timeline](docs/compare-chart.webp)

| Logging a barbell lift | Logging a dumbbell lift |
| --- | --- |
| ![Log form with the plates to load and a new record warning](docs/log.webp) | ![Log form with a pair of dumbbells and a new record warning](docs/log-dumbbells.webp) |

| Your streak | When a lift stalls, the advice changes |
| --- | --- |
| ![The streak page: a 68-day streak with a flame, best and weekly streaks and ticked milestones](docs/streak.webp) | ![Advice to lighten the load after a bench press plateau](docs/plateau.webp) |

| The first thing a friend sees | Choosing a username the first time |
| --- | --- |
| ![The login page: We got you, bro, a Continue with Google button, and the neon sign](docs/login.webp) | ![Welcome page showing the Google address, a suggested username and a Create account button](docs/welcome.webp) |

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

**4. Open <http://127.0.0.1:8000> in your browser and type a username.** Until Google sign-in is set up, the app lets you in with just a username, and only on this computer. Then choose **Add sample workouts** to look around, or **Log a set** to start for real.

To stop the app, press Ctrl+C in the terminal. Next time, you only need step 3. On Mac or Linux, run `source .venv/bin/activate` first.

### Try sharing and averages on your own

Sharing and averages need other people. To see them working straight away, add the demo lifters by running this in the project folder (the app can keep running):

```bash
python -m gym_tracker --add-demo-people
```

That adds twelve made-up lifters with ten weeks of training each, a range of bodyweights and heights, and a **Demo** label. Nobody can log in as them. They share their progress with every account, including ones you create later, and their lifts count in averages. Open **Friends** and **Averages** to see them. To remove them and their workouts:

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
python -m gym_tracker --reports                    # see the posts and comments people have reported
python -m gym_tracker --take-down NUMBER           # delete what a report is about
python -m gym_tracker --dismiss-report NUMBER      # leave it up, and finish with the report
python -m gym_tracker --reset-password USERNAME    # for an account from before Google sign-in (see Upgrading)
python -m gym_tracker --help                       # list every option
```

Your workouts are saved in `instance/gym.db` inside the project folder, next to a generated `instance/secret_key` and, once you set it up, `instance/google.json`. All three are left out of Git. To back up everything, copy `gym.db`. Each person can also use **Export CSV** on their profile.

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

1. Go to [console.cloud.google.com](https://console.cloud.google.com) and sign in with your Google account. Create a project, called something like **Spot Me Bro**.
2. Search for **Google Auth Platform** at the top and open it. Press **Get started**, then fill in:
   - **App name:** Spot Me Bro (people see this on Google's sign-in page)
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

Open `https://yourname.pythonanywhere.com`, press **Continue with Google**, and choose your username. Then send your friends the link. Once they've made accounts, share your progress with them on the **Friends** page.

### Keeping it running

- **Backups** make themselves: the first page someone opens each day copies the database into `instance/backups`, and about a week of copies are kept. To see them, reports and the contact email on the website, run `~/gym-venv/bin/python -m gym_tracker --owner your-username`, then open **Account settings**, **Running the site**. Download a copy from there every week or two, as the others are on the same disk. To put one back, run `~/gym-venv/bin/python -m gym_tracker --restore gym-2026-12-30.db.gz` and reload the website.
- **Once a month,** log in to PythonAnywhere and press **Run until 1 month from today** on the **Web** tab. Free websites switch off if nobody does, and PythonAnywhere emails you a reminder before that happens.
- **To update it** after new code is pushed to GitHub, run this in a Bash console, then press **Reload** on the **Web** tab:

  ```bash
  cd ~/gym-progress-tracker && git pull && ~/gym-venv/bin/pip install -r requirements.txt
  ```

- **To back it up,** open the **Files** tab, go to `gym-progress-tracker/instance` and download `gym.db`.
- **Reports.** If your friends use stories and posts, check now and then for anything reported: `python -m gym_tracker --reports`.
- **Demo lifters** count in everyone's averages, so leave them off a site your friends use for real.

### Google sign-in on your own computer

Without Google set up, the tracker on your computer lets you in with just a username, and only from that computer. To use Google there too, create a second client for testing, as Google's policies ask, ideally in a second project. Give it the redirect URI `http://127.0.0.1:8000/login/google/callback`, then run `python -m gym_tracker --setup-google` on your computer and leave the website's address empty.

## Run the tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

There are over 3,000 tests. They cover the maths, form validation, the database and its upgrades, every page, exercise search (in Python and in the browser's JavaScript, which have to agree), what a workout is called, compression and caching, Google sign-in, keeping each person's lifts and email address private, sharing, comparing, averages, CSV export and the command-line tools, plus a sweep that checks every plate load from 20 kg to 500 kg in 0.25 kg steps. The Google sign-in tests use a fake Google that checks the client secret, the redirect address and the PKCE verifier the way the real one does, and they try forged, replayed, expired and tampered sign-ins. GitHub runs the tests on Linux, Windows and macOS for every push.

## How the numbers work

- **Estimated one-rep max** uses the Epley formula: weight × (1 + reps ÷ 30). A single rep counts as the weight itself. A workout's best set is the one with the highest estimate.
- **A personal record** is a workout whose best estimate beats every earlier workout. Your first workout sets the baseline.
- **A plateau** means the best estimate from your last 3 workouts is less than 1% above your best from before them.
- **The trend** is a least-squares line through your last 8 workouts, in kg per week. It needs at least 3 workouts spread over 2 weeks.
- **Weights** for barbell lifts are the total, including the 20 kg bar. For dumbbells, log the weight of one dumbbell.
- **Next-workout advice** starts from the best set of your last workout. After a record, or matching your best, add 2.5 kg (1 kg for lifts under 20 kg, or dumbbells under 10 kg, to match a typical dumbbell rack). On a plateau, drop to about 90%, rounded to a weight you can load. Otherwise keep the weight and add a rep.
- **Plates** are the fewest per side on a 20 kg bar, from 25, 20, 15, 10, 5, 2.5, 1.25, 0.5 and 0.25 kg. The Python and JavaScript versions use the same method, counted in whole quarter-kilograms so rounding can't creep in.
- **The day streak** is a run of workouts with no more than three rest days in a row between them. It counts every day from the run's first workout to its latest, rest days included. Rest days after your latest workout count once you train again; rest a fourth day and the streak ends. Logging a missed workout with its real date fills the gap.
- **The weekly streak** counts Monday-to-Sunday weeks in a row with at least one workout. The current week only breaks it once the week is over.
- **Badges** are worked out from your logged sets every time the page loads, so workouts from before badges existed count, and deleting a set takes back any badge it earned. The date shown is the day you first reached it.
- **Strength badges** count barbell lifts recognised by name (squat, bench press, deadlift and overhead press), using the heaviest weight lifted for at least one rep, bar included, never the estimated max. Easier variations don't count: Romanian, stiff-leg and trap bar deadlifts, goblet, hack and split squats, decline bench and push press. Plate badges count 20 kg plates on each side of a 20 kg bar, so one plate is 60 kg, two is 100 kg, three is 140 kg and so on. Bodyweight badges use the bodyweight on your account page.
- **Day streak badges** (7, 30, 100 and 365 days) need a day streak that long at any point. **Weekly streak badges** need that many Monday-to-Sunday weeks in a row with a workout, at any point. **Plateau breaker** needs a record on a lift that was on a plateau just before it.
- **The daily target** starts from the [Mifflin-St Jeor equation](https://pubmed.ncbi.nlm.nih.gov/2305711/) for energy used at rest, times an activity factor of 1.2 to 1.725. Losing weight takes off 20% (at most 500 kcal); building muscle adds 10%, gaining weight 15% and getting stronger 5%. Protein is 1.6 to 2 g per kg, inside the [ISSN range](https://pubmed.ncbi.nlm.nih.gov/28642676/), fat is a quarter of the calories and carbs are the rest. It never goes below what your body uses at rest, under-18s get no calorie target, and nobody underweight is given one for losing weight.
- **What people like you usually lift** matches the time and strength levels in [Santos Junior et al. (2021)](https://www.researchgate.net/publication/349287497_Classification_and_Determination_Model_of_Resistance_Training_Status). For men the bench press goes up to 0.6, 1.0 and 1.2 times bodyweight by 2 months, 1 year and 3 years; the squat 0.8, 1.2 and 1.5; the deadlift 1.0, 1.5 and 1.8. Women have their own numbers. Those are the researchers' guide, not a survey. Past a BMI of 30, the bodyweight at that BMI is used, which is the only part height plays. The competitors' numbers are medians of 290,122 lifters' latest raw meets from [OpenPowerlifting](https://www.openpowerlifting.org) (public domain), made by `tools/build_strength.py`. Under-18s see neither.
- **Workout names** like "Push day" on photos and Home come from the main muscle of each exercise, weighted by sets: three quarters of a workout decides its name, otherwise it's "Upper body" or "Full body". Deadlifts count as a pull on a pull day and as legs otherwise. You can type your own name on the photo page.
- **The body map** counts sets from the last 7 days towards the muscles each exercise mainly trains. Muscles that only help show faintly. It gets brighter at 5 and 10 sets. Exercises that aren't in the library can't be counted, and Home says so.
- **How long you trained** is the time between logging your first and last set, plus 5 minutes for the last one. If they're under 10 minutes or over 4 hours apart it's left off, as the sets were probably typed in afterwards. You can change it.
- **Food numbers** are USDA's values per 100 g, scaled to the grams you ate. Each entry keeps its own numbers, so a later database update never changes your history. Day totals add up the foods that list a nutrient, and the page says when some don't. Daily values are the US FDA's for adults. Portions are USDA's household measures, like "1 medium (118 g)", which is where the grams come from.
- **Dishes from recipes** add up USDA's values for each ingredient of a typical recipe, then divide by the weight of the finished dish, which is how USDA works out mixed dishes too. The recipes are in `tools/recipes.txt`. Yours will differ, so the app says where the numbers are from.
- **The food scanner** scores all 845 foods. TinyCLIP turns the photo into 512 numbers, and each food has 512 of its own, worked out from a description or two of how it looks: the closer, the likelier. The app's own model adds its probabilities for the 101 dishes it was trained on. The percentages come from the two together. When something that isn't food matches about as well as any food, it says it can't see any. Adding a food also saves the photo's 512 numbers on your phone, and later photos that are close to them are lifted. In a test, one earlier photo of a dish took the first guess from 64% right to 72%.
- **Comparisons and averages** use each person's best estimated max. Lifts are matched by name, whatever the capitals and spacing, and by equipment, so dumbbell curls are never mixed with barbell curls.
- **Your weight class** is everyone whose bodyweight is within 5 kg of yours, either way. **Your height class** is a 3-inch band lined up so 5′7″–5′9″ is one of them; the others are 5′4″–5′6″, 5′10″–6′0″ and so on.
- **Averages leave you out** and only appear once at least 2 other people are in them, so nobody's own numbers can be picked out. Sample workouts never count, and anyone can turn off "Count my lifts in other people's averages" on their account page.

## How it's built

| Path | What it does |
| --- | --- |
| `gym_tracker/analytics.py` | Estimated max, sessions, records, plateaus, trend, advice and streaks, as plain functions |
| `gym_tracker/streaks.py` | Day streaks: runs of workouts, where the streak stands today, milestones and the calendar, as plain functions |
| `gym_tracker/targets.py` | The suggested daily calories and macros, as plain functions |
| `gym_tracker/standards.py` | What people like you usually lift, as plain functions |
| `gym_tracker/workouts.py`, `training.py`, `plan.py`, `week.py`, `cardio.py` | Doing a workout, the days they go round in, and cardio |
| `gym_tracker/tips.py` | Tips, and the list of what's easy to miss |
| `gym_tracker/compare.py` | Weight and height classes, group averages and matching lifts between two people, as plain functions |
| `gym_tracker/friends.py` | Loads both sides for the score cards and the Compare tab |
| `gym_tracker/versus.py` | The head-to-head page: the score, the set to beat, muscles trained and the last two weeks, as plain functions |
| `gym_tracker/google_auth.py` | Google sign-in with OpenID Connect: the settings, the trip to Google and back, and checking what Google sends |
| `gym_tracker/auth.py` | Username rules, and the password checks used when moving an account from before Google sign-in |
| `gym_tracker/plates.py` | The plate calculator |
| `gym_tracker/forms.py` | Checks the log and profile forms and explains any problem |
| `gym_tracker/db.py` | SQLite tables, queries and upgrades from older databases. Every workout query takes an account id |
| `gym_tracker/lifts.py` | Loads an account's lifts with their stats, totals and record history |
| `gym_tracker/accounts.py` | Logging in and out, choosing a username, moving old accounts, the account page, and who is logged in |
| `gym_tracker/views.py` | The workout pages: Home and what's next, logging, progress, workout photos, exercise history, deleting, sample workouts, CSV export |
| `gym_tracker/pictures.py` | Checks a profile picture really is a small square JPEG |
| `gym_tracker/social.py` | Sharing, profiles and their pictures, the comparison page and averages |
| `ios/` | The iPhone and Apple Watch app, with [its own README](ios/README.md) |
| `gym_tracker/api.py`, `api_food.py`, `api_you.py`, `api_friends.py` | What the iPhone app signs in and talks to: workouts, food, your badges, averages and profile, and friends, stories and posts |
| `tools/build_app_files.py` | Makes the app's copies of the website's files: the body map, the fonts, and the photo and scanner code |
| `gym_tracker/static/js/photo-studio.js`, `photo-styles.js` | Workout and meal photos: moving, the camera and sharing, and drawing each style. The website and the iPhone app both use them |
| `gym_tracker/feed.py` | Stories and posts: the pages, turning them on, sharing, reacting, commenting and reporting |
| `gym_tracker/posts.py` | Stories and posts in the database, and who's allowed to see each one |
| `gym_tracker/data/exercises.txt` | The 480 exercise guides: names and other names they go by, muscles, steps and pictures. Add one here, then run `tools/copy_exercise_pictures.py` |
| `gym_tracker/exercise_library.py` | Reads the exercise guides, filters them, and searches them with typos forgiven |
| `gym_tracker/library.py` | The exercise finder and guide pages |
| `gym_tracker/muscles.py` | The body map's areas, what the last week trained, and naming a workout, as plain functions |
| `gym_tracker/delivery.py` | Speed: compression, long-lived caching, and pages loaded ahead of time |
| `gym_tracker/badges.py` | The badge catalogue, each badge's medal, and when each badge was earned, as plain functions |
| `gym_tracker/foods.py` | The nutrition database: looking up foods, portions, nutrients and pictures, search with everyday foods first, and what the scanner shows for each food |
| `gym_tracker/food_data.py` | The nutrients and their daily values, and the everyday foods |
| `gym_tracker/nutrition.py` | The food log pages: each day, search, adding a food, meal ideas, targets, the scanner page and meal photos |
| `gym_tracker/meals.py` | The example meals in `data/meals.txt`, with their calories added up from their foods |
| `gym_tracker/pwa.py` | Makes the site installable: the manifest, service worker and offline page. Also serves the scanner's engine and models, and the credits page |
| `gym_tracker/data/foods.sqlite` | 13,884 foods from USDA's SR28 and FNDDS 2019-2020 databases (`tools/build_food_db.py`), 222 dishes worked out from recipes (`tools/build_recipes.py`), and a picture for each (`tools/build_food_pictures.py`) |
| `gym_tracker/data/dishes.csv` | The 845 foods the scanner knows: what to log for each, and how it looks |
| `gym_tracker/data/food_photos.csv` | Who took each food photo, its licence and where it's from |
| `gym_tracker/static/js/food-model.js` | Names the food in a photo with ONNX Runtime Web |
| `gym_tracker/static/js/food-scan.js` | The scan page: your photo, the guesses, scanning one part of it, and learning from what you add |
| `ml/` | Builds the scanner: shrinks TinyCLIP to 4-bit weights, turns descriptions into numbers, trains the app's own model (with a Colab notebook), and measures it all |
| `gym_tracker/demo_people.py` | The demo lifters |
| `gym_tracker/web.py` | Creates the app and sets security headers and error pages |
| `gym_tracker/csrf.py` | Protects every form against cross-site request forgery |
| `gym_tracker/sample_data.py` | The ten weeks of sample workouts |
| `gym_tracker/templates/` | Jinja templates, and `sw.js`, the service worker |
| `gym_tracker/static/js/app.js` | Barbell and dumbbell animations, live log preview, account menu, toasts, confetti and the confirm dialog |
| `gym_tracker/static/js/fast-pages.js` | Loads the next pages early and shows a tap has worked straight away |
| `gym_tracker/static/js/exercise-finder.js` | The exercise finder: filters as you tap and searches as you type, with `exercise-search.js` |
| `gym_tracker/static/js/progress-chart.js` | Chart.js charts with tabs, tooltips and the draw-in animation |
| `gym_tracker/static/js/race-chart.js` | The side-by-side chart on the comparison page |
| `gym_tracker/static/js/photo-styles.js` | Draws workout and meal photos on a canvas: the nine styles, the colour looks and the three shapes |
| `gym_tracker/static/js/workout-photo.js` | The photo pages: picking, moving and zooming your photo, then sharing or saving it |
| `gym_tracker/static/js/story.js`, `feed.js` | Watching stories, and reactions |
| `gym_tracker/static/js/tabs.js` | The tabs on your profile |
| `gym_tracker/static/body.svg` | The front and back body map, built by `tools/build_body_map.py` |
| `gym_tracker/static/css/app.css` | All the styles |
| `tests/` | The pytest suite |

Design decisions:

- **Look.** A gym at midnight: near-black surfaces and one lime light, which marks what you can tap and what you've trained. Plate colours follow the international competition colour code and are used only for plates, avatars, badges and celebrations. Status colours always come with an icon or a label. The logo is a barbell in a speech bubble, with weight plates for the o's.
- **Type.** Barlow, with Barlow Condensed for headings and big numbers. Workout photos add an instant-film hand, a receipt mono and a magazine serif, all bundled.
- **The pictures.** The neon sign, the rack and the plates on Home are a 3D gym modelled in Python and path-traced with [Mitsuba](https://www.mitsuba-renderer.org) for this app, so there's no stock photo or licence to worry about. `tools/gym_scene.py` draws them.
- **Photos in Safari.** Safari can't narrow a variable font or use filters on a canvas, so the tall lettering is its own font file, and the colour looks are built from blend modes. The styles were checked in WebKit as well as Chromium.
- **Speed.** Hosted for free, the site can be an ocean away, where every round trip costs a quarter of a second or more. So pages are gzipped (the exercise page goes from 73 KB to 9 KB, and the browser keeps the full list of 480 exercises, so it's only sent once), static files are cached for a year under addresses that change whenever the file does, and a service worker loads the tab bar's pages in the background and any other page as your finger touches its link. Kept pages are shown for 5 minutes at most and thrown away the moment you save something or sign out. The installed app opens on Home as you left it, then brings it up to date a moment later without losing your place. In a test with 280 ms of added delay, going between tabs took about 0.14 seconds, down from 0.44. Loading ahead never touches the session cookie, so it can't swallow a message or undo a sign-out, and form tokens are masked so that compression can't leak them (the BREACH attack). If a page still takes a moment, its outline shows straight away.
- **Motion.** Movement shows what changed: plates slide on while the number climbs, dumbbells drop onto the floor, bars grow to their values, chart lines draw in, and records burst into confetti. If your system asks for reduced motion, everything appears in its final state instead.
- **Accounts and privacy.** Every workout query is scoped to one account, so a page can't show someone else's lifts by accident, and a link to another person's exercise just says "Page not found". You only see someone's progress if they share it with you. Email addresses are only ever shown to their owner, and suggested usernames come from your first name, never your address. Bodyweight and height are never shown to anyone, so profiles leave out bodyweight badges, which would give away a bound on your bodyweight next to your heaviest lifts. Averages need at least 2 other people.
- **Google sign-in.** The server-side OpenID Connect flow, written out in `google_auth.py` with no sign-in library, so every check can be read and tested. Each trip to Google carries a random state, a nonce and a PKCE challenge, kept in the signed session cookie. The code is swapped for an ID token directly with Google over HTTPS using the client secret, which Google's guide says makes the token trustworthy without checking its signature. Its issuer, audience, expiry and nonce are still checked, and people are recognised by Google's account id, which never changes, rather than their email address, which can. The tracker asks only for your name and email.
- **Security.** Logging in starts a fresh session, and **Log out everywhere else** ends every other one. The login page only ever sends you back to a page on this site. Online, cookies only travel over HTTPS and the site sends HSTS. Forms carry CSRF tokens. A strict Content Security Policy allows only the app's own scripts. Everything is escaped, the SQL uses parameters, and the CSV export stops names from being run as spreadsheet formulas. The username-only sign-in is switched on only by `python -m gym_tracker` listening on this computer's own address, and then pages are only served to addresses that mean this computer, so another website can't reach them through a look-alike domain. Moving an old account checks its password hash (PBKDF2-SHA256, 600,000 rounds) with a limit of five wrong tries in 15 minutes.
- **Offline.** Chart.js, the fonts and the icons are bundled, so nothing loads from a CDN.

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

## Licence

Copyright © 2026 Gautam Verma. All rights reserved. You're welcome to read the code and run it on your own computer to try it out, but not to reuse it: see [`LICENSE`](LICENSE). Parts made by other people keep their own licences, listed in [`THIRD_PARTY.md`](THIRD_PARTY.md).

The app has a [privacy policy](https://gautamverma.pythonanywhere.com/privacy) and [terms of use](https://gautamverma.pythonanywhere.com/terms).

## Credits

The app bundles [Chart.js](https://www.chartjs.org) (MIT licence), the [Barlow](https://github.com/jpt/barlow), [Archivo](https://github.com/Omnibus-Type/Archivo), [Instrument Serif](https://github.com/Instrument/instrument-serif), [IBM Plex Mono](https://github.com/IBM/plex), [Dela Gothic One](https://github.com/syakuzen/DelaGothic), [Yuji Boku](https://github.com/Kinutafontfactory/Yuji), [Reggae One](https://github.com/fontworks-fonts/Reggae) and [Covered By Your Grace](https://fonts.google.com/specimen/Covered+By+Your+Grace) fonts (SIL Open Font License), icons from [Lucide](https://lucide.dev) (ISC licence), the body map from [react-native-body-highlighter](https://github.com/HichamELBSI/react-native-body-highlighter) (MIT licence) and [ONNX Runtime Web](https://onnxruntime.ai) (MIT licence). See [`gym_tracker/static/vendor/LICENSES.md`](gym_tracker/static/vendor/LICENSES.md).

Exercise data by [RepDB](https://repdb.co): most of the exercise pictures in `gym_tracker/static/exercises` come from RepDB's free tier, which allows them inside an app with a visible credit. The library and every guide link to RepDB. The licence doesn't allow republishing the pictures as a dataset; see [`gym_tracker/static/exercises/CREDITS.md`](gym_tracker/static/exercises/CREDITS.md). The guides' text is the app's own. The ones with a dark background are from [Open Exercise Illustrations](https://github.com/hitmanrepo/open-exercise-illustrations), which is public domain (CC0).

Nutrition data from the U.S. Department of Agriculture: [SR28](https://www.ars.usda.gov/northeast-area/beltsville-md-bhnrc/beltsville-human-nutrition-research-center/methods-and-application-of-food-composition-laboratory/mafcl-site-pages/sr11-sr28/) and [FNDDS 2019-2020](https://fdc.nal.usda.gov) via FoodData Central, which are in the public domain. `tools/build_food_db.py` rebuilds `gym_tracker/data/foods.sqlite` from USDA's files.

The food photos are by photographers on Wikimedia Commons, Unsplash and other free sources. The app's **Credits** page and [`gym_tracker/data/food_photos.csv`](gym_tracker/data/food_photos.csv) list who took each one, its licence and a link. They're cropped, and the ones under CC BY-SA stay under that licence. The food icons are [Ingredient Icons](https://github.com/EBf-Studio/ingredient-icons) (CC0) and Microsoft's [Fluent emoji](https://github.com/microsoft/fluentui-emoji) (MIT licence).

The food scanner uses [TinyCLIP](https://github.com/wkcn/TinyCLIP) (MIT licence; Wu and others, "TinyCLIP: CLIP Distillation via Affinity Mimicking and Weight Inheritance", ICCV 2023), shrunk for phones. Its numbers for some Southeast Asian dishes also learned from 159 openly licensed photos, listed in [`ml/scanner_photos.csv`](ml/scanner_photos.csv), and 448 foods from 20,616 CC BY photos in Open Images and [MyFoodRepo](https://doi.org/10.3389/fnut.2022.875143), listed in [`ml/lesson_photos.csv`](ml/lesson_photos.csv). The app's own model is trained on [Food-101](https://data.vision.ee.ethz.ch/cvl/datasets_extra/food-101/) (Bossard, Guillaumin and Van Gool, "Food-101: Mining Discriminative Components with Random Forests", ECCV 2014). Food-101's photos belong to the people who took them and its licence allows scientific fair use, so replace that model before using the app commercially.
