# Spot Me Bro for iPhone and Apple Watch

A SwiftUI app that uses the same account and workouts as the website. Five tabs:

- **Today:** your friends' stories and posts, your streak, today's plan, how you're doing against each friend, food, muscles trained this week, your next badge, what people like you lift and recent workouts. A new record offers itself to your friends, and nothing is shared until you say so.
- **Food:** log food by day and meal, search 14,000 foods, scan your plate, meal ideas you log with one tap, daily targets and the full breakdown.
- **Log:** find an exercise by name, muscle or equipment, then log sets with drops and the plates to load. Cardio too, with what each machine shows.
- **Progress:** each lift's chart, records, advice for next time and what people like you lift. Edit or delete anything you logged.
- **You:** your picture and banner, details and goal, records, badges, streak, averages, friends, weekly plan and account.

**Photos** are a swipe away, like a camera kept beside Today: put a workout or a meal on a picture in nine styles, line the words up with the camera live, then share it to your story, your posts or Instagram.

There's also Apple Health, a rest timer on the Lock Screen, widgets, and an Apple Watch app with live heart rate.

![The app on a simulated iPhone and Apple Watch: today's plan with friends' stories, a set logged, the rest timer on the Lock Screen, food, the scanner, a workout photo, head to head with a friend, the exercise finder, a lift, badges, the watch and the widgets](../docs/iphone-app.webp)

## Put it on your iPhone

It's free, and needs a Mac.

1. Install **Xcode** from the Mac App Store and open it once. When it asks, download **iOS** and **watchOS**.
2. In Terminal: `git clone https://github.com/contactgautamverma0-crypto/gym-progress-tracker.git`, then `open gym-progress-tracker/ios/SpotMeBro.xcodeproj`.
3. In Xcode, open **Settings > Accounts** and add your Apple Account.
4. Click **SpotMeBro** at the top of the left sidebar. Under **Targets**, pick **SpotMeBro**, open **Signing & Capabilities** and choose your name as the **Team**. Do the same for **SpotMeBroWidgets** and **SpotMeBroWatch**.
5. Plug in your iPhone and tap **Trust**. On the iPhone, turn on **Settings > Privacy & Security > Developer Mode** and restart it.
6. Pick your iPhone at the top of Xcode and press **▶**.
7. The first time, the iPhone says the developer isn't trusted. Open **Settings > General > VPN & Device Management**, tap your Apple Account and tap **Trust**. Then open the app.

For the watch, turn on Developer Mode there too, then pick the **SpotMeBroWatch** scheme and your watch at the top of Xcode and press **▶**. Sign in on the iPhone and the watch follows.

With a free Apple Account the app stops opening after 7 days. Press **▶** again to renew it. Your workouts are safe, because they're in your account. If Xcode says the bundle identifier is taken, change `APP_ID` in the project's build settings to something of your own.

## Try it without your own data

```
python ios/demo_server.py
```

This starts a copy of the website with made-up workouts and prints a key. In Xcode, open **Product > Scheme > Edit Scheme > Run > Arguments** and add the environment variables `SPOT_SERVER` (`http://localhost:8000`) and `SPOT_KEY`. They only work in debug builds.

## How it's put together

| Folder | What's in it |
| --- | --- |
| `Shared/` | Used by the app, the widgets and the watch: what the website sends, sending it back, signing in, the rest timer, Apple Health and the look |
| `App/` | The iPhone and iPad screens |
| `Widgets/` | The Home Screen and Lock Screen widgets, and the rest timer in the Dynamic Island |
| `Watch/` | The Apple Watch app |
| `Tests/`, `UITests/` | Checks on the logic, and a walk through the real app against a copy of the website |

- **Signing in** happens on the website, in Apple's sign-in sheet, so the app never sees a Google password. The website gives the app a code that works once. The app swaps it for its own key using PKCE and keeps the key in the keychain.
- **No signal?** Sets are kept on the phone and sent later. Each has its own id, so none is logged twice.
- **One source for both.** The body map, the fonts, and the code that draws photos and names food come from the website's files (`python tools/build_app_files.py`), and a test fails if the two drift apart. Photos and the scanner run in a small web page inside the app (`LocalPage.swift`), so they come out the same as on the website.
- **The scanner's models** are too big to keep twice in this repository, so the app downloads them from the website the first time you scan something, and again only when they change.
- **GitHub builds it** on a Mac for every change, runs the tests on a simulated iPhone and keeps pictures of each screen.
