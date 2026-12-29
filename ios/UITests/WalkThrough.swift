import XCTest

/// Uses the app the way you would, against a real copy of the website, and keeps a picture of each screen.
final class WalkThrough: XCTestCase {
    @MainActor private func picture(_ name: String) {
        let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor private func open(key: Bool = true, scan: String? = nil) throws -> XCUIApplication {
        let settings = ProcessInfo.processInfo.environment
        guard let server = settings["SPOT_SERVER"], let secret = settings["SPOT_KEY"] else {
            throw XCTSkip("Needs a test copy of the website. See ios/README.md.")
        }
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SPOT_SERVER"] = server
        app.launchEnvironment["SPOT_SCAN"] = scan
        app.launchEnvironment["SPOT_ROOM"] = settings["SPOT_ROOM"]  // TEMPORARY
        if key { app.launchEnvironment["SPOT_KEY"] = secret } else { app.launchEnvironment["SPOT_FRESH"] = "1" }
        app.launch()
        // A busy test computer can take too long to answer the very first time.
        if key, !app.buttons["streak"].waitForExistence(timeout: 60), app.buttons["Try again"].exists { app.buttons["Try again"].tap() }
        return app
    }

    @MainActor private func allow() {
        let button = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
        guard button.waitForExistence(timeout: 6) else { return }
        for _ in 0..<4 where button.exists {  // a tap while it's still sliding in doesn't count
            sleep(1)
            if button.exists { button.tap() }
            sleep(1)
        }
    }

    @MainActor func testSignInScreen() throws {
        let app = try open(key: false)
        XCTAssertTrue(app.buttons["Sign in"].waitForExistence(timeout: 20))
        picture("1-sign-in")
    }

    /// The real thing: Apple's sheet, the website's sign-in, and back with a key.
    @MainActor func testSigningIn() throws {
        let app = try open(key: false)
        app.buttons["Sign in"].tap()
        let ask = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Continue"]
        XCTAssertTrue(ask.waitForExistence(timeout: 60))
        sleep(1)
        ask.tap()
        let name = app.webViews.textFields.firstMatch, connect = app.webViews.buttons["Connect"]
        var there = false
        for _ in 0..<3 where !there {  // what you type while the page is still loading is lost
            if name.waitForExistence(timeout: 30) {
                sleep(2)
                name.tap()
                name.typeText("gautam\n")
            }
            there = connect.waitForExistence(timeout: 20)
        }
        picture("1b-connect")
        XCTAssertTrue(there)
        connect.tap()
        // Someone who's just signed in gets shown around, once.
        let next = app.buttons["next-slide"]
        let tour = next.waitForExistence(timeout: 30)
        sleep(2)
        picture("1c-tour")
        XCTAssertTrue(tour)
        for slide in 2...5 {
            next.tap()
            sleep(1)
            picture("1c-tour-\(slide)")
        }
        next.tap()
        let today = app.buttons["plan-Bench press"].waitForExistence(timeout: 30)
        picture("1d-signed-in")
        XCTAssertTrue(today)
    }

    /// Scrolls until something is on screen and can be tapped.
    @MainActor private func reach(_ item: XCUIElement, in app: XCUIApplication, up: Bool = true) {
        for go in 0..<16 {
            let place = item.exists ? item.frame : .zero
            if !place.isEmpty, item.isHittable, place.maxY < app.frame.maxY - 120, place.minY > 90 { return }
            // It might have gone past it. Something that isn't there at all could be either way.
            let on = place.isEmpty ? (go < 9) == up : place.midY > app.frame.midY
            let from = app.coordinate(withNormalizedOffset: CGVector(dx: 0.96, dy: on ? 0.7 : 0.35)), to = app.coordinate(withNormalizedOffset: CGVector(dx: 0.96, dy: on ? 0.35 : 0.7))
            from.press(forDuration: 0.05, thenDragTo: to, withVelocity: .fast, thenHoldForDuration: 0.1)
        }
    }

    @MainActor private func said(_ words: String, in app: XCUIApplication) -> Bool {
        app.staticTexts.matching(NSPredicate(format: "label CONTAINS[c] %@", words)).firstMatch.waitForExistence(timeout: 20)
    }

    @MainActor func testFood() throws {
        let app = try open()
        app.tabBars.buttons["Food"].tap()
        XCTAssertTrue(app.buttons["search-foods"].waitForExistence(timeout: 30))
        sleep(4)
        picture("40-food")
        app.buttons["search-foods"].tap()
        let search = app.searchFields.firstMatch
        XCTAssertTrue(search.waitForExistence(timeout: 15))
        sleep(3)
        picture("41-everyday")
        search.tap()
        search.typeText("greek yog")
        let yoghurt = app.buttons.matching(NSPredicate(format: "identifier BEGINSWITH 'food-Greek yog'")).firstMatch
        XCTAssertTrue(yoghurt.waitForExistence(timeout: 20))
        sleep(2)
        picture("42-search")
        yoghurt.tap()
        XCTAssertTrue(app.buttons["add-food"].waitForExistence(timeout: 20))
        app.buttons["More how many"].firstMatch.tap()
        sleep(2)
        picture("43-portion")
        app.buttons["add-food"].tap()
        XCTAssertTrue(said("Added Greek yog", in: app))
        sleep(2)
        picture("44-added")
        reach(app.buttons["add-dinner"], in: app)
        sleep(3)
        picture("45-ideas")
        reach(app.staticTexts["Macros and fats"], in: app)
        picture("46-nutrients")
        reach(app.buttons["targets"], in: app)
        app.buttons["targets"].tap()
        XCTAssertTrue(app.buttons["Use this target"].waitForExistence(timeout: 10))
        sleep(1)
        picture("47-targets")
        app.buttons["Use this target"].tap()
        XCTAssertTrue(said("Targets saved", in: app))
        app.swipeDown(velocity: .fast)
        app.swipeDown(velocity: .fast)
        sleep(2)
        picture("48-with-a-target")
    }

    @MainActor func testMealIdeas() throws {
        let app = try open()
        app.tabBars.buttons["Food"].tap()
        XCTAssertTrue(app.buttons["search-foods"].waitForExistence(timeout: 30))
        let idea = app.buttons.matching(NSPredicate(format: "identifier BEGINSWITH 'idea-'")).firstMatch
        reach(app.buttons["add-dinner"], in: app)
        XCTAssertTrue(idea.waitForExistence(timeout: 20))
        idea.tap()
        XCTAssertTrue(app.buttons["log-meal"].waitForExistence(timeout: 15))
        sleep(3)
        picture("49-idea")
        app.buttons["log-meal"].tap()
        XCTAssertTrue(said("Added", in: app))
    }

    @MainActor func testBadgesStreakAndAverages() throws {
        let app = try open()
        XCTAssertTrue(app.buttons["streak"].waitForExistence(timeout: 30))
        reach(app.buttons["food-card"], in: app)
        sleep(2)
        picture("50-today-more")
        let usual = app.descendants(matching: .any)["usual-card"].firstMatch
        reach(usual, in: app)
        XCTAssertTrue(usual.label.contains("Bench press") && usual.label.contains("You: "), usual.label)
        sleep(1)
        picture("51-today-rest")
        reach(app.buttons["next-badge"], in: app, up: false)
        app.buttons["next-badge"].tap()
        XCTAssertTrue(app.staticTexts["Closest to unlocking"].waitForExistence(timeout: 20))
        sleep(1)
        picture("52-badges")
        reach(app.staticTexts["Showing up"], in: app)
        app.swipeUp()
        sleep(1)
        picture("53-badges-more")
        app.navigationBars.buttons.firstMatch.tap()

        app.tabBars.buttons["You"].tap()
        sleep(3)
        picture("54-you")
        reach(app.buttons["Averages"], in: app)
        sleep(1)
        picture("55-you-more")
        app.buttons["Records"].tap()
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'Your strongest lift'")).firstMatch.waitForExistence(timeout: 20))
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Deadlift'")).firstMatch.tap()
        sleep(2)
        picture("55b-records")
        app.navigationBars.buttons.firstMatch.tap()
        app.buttons["Averages"].tap()
        XCTAssertTrue(app.staticTexts["For your size and time lifting"].waitForExistence(timeout: 20))
        sleep(1)
        picture("56-averages")
        reach(app.staticTexts["People on Spot Me Bro"], in: app)
        app.swipeUp()
        sleep(1)
        picture("57-people")
        app.navigationBars.buttons.firstMatch.tap()
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Streak'")).firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Milestones"].waitForExistence(timeout: 20))
        sleep(1)
        picture("58-streak")
        reach(app.staticTexts["How streaks work"], in: app)
        picture("59-streak-more")
    }

    @MainActor func testDetailsAndAccount() throws {
        let app = try open()
        app.tabBars.buttons["You"].tap()
        XCTAssertTrue(app.buttons["details"].waitForExistence(timeout: 30))
        app.buttons["details"].tap()
        XCTAssertTrue(app.buttons["save-details"].waitForExistence(timeout: 20))
        sleep(1)
        picture("60-details")
        let stronger = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Get stronger'")).firstMatch
        reach(stronger, in: app)
        stronger.tap()
        reach(app.staticTexts["Sex"], in: app)
        picture("61-details-more")
        app.buttons["save-details"].tap()
        XCTAssertTrue(app.staticTexts["Your daily target"].firstMatch.waitForExistence(timeout: 20))
        sleep(1)
        picture("62-target")
        app.buttons["Not now"].tap()

        reach(app.buttons["Account settings"], in: app)
        app.buttons["Account settings"].tap()
        XCTAssertTrue(app.textFields["username"].waitForExistence(timeout: 20))
        sleep(1)
        picture("63-account")
        app.buttons["Export your sets"].tap()
        sleep(5)
        picture("64-export")
    }

    @MainActor func testLiftAndEditing() throws {
        let app = try open()
        app.tabBars.buttons["Progress"].tap()
        let lift = app.buttons.matching(NSPredicate(format: "label CONTAINS 'Deadlift'")).firstMatch
        XCTAssertTrue(lift.waitForExistence(timeout: 30))
        lift.tap()
        XCTAssertTrue(app.staticTexts["Next workout"].waitForExistence(timeout: 20))
        sleep(2)
        picture("70-lift")
        reach(app.staticTexts["History"], in: app)
        sleep(1)
        picture("71-lift-chart")
        let edit = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Edit '")).firstMatch
        reach(edit, in: app)
        picture("72-history")
        edit.tap()
        XCTAssertTrue(app.buttons["save-workout"].waitForExistence(timeout: 20))
        sleep(1)
        picture("73-edit")
        let weight = app.textFields.matching(NSPredicate(format: "label == 'Set 1 weight'")).firstMatch
        weight.tap()
        weight.typeText(String(repeating: XCUIKeyboardKey.delete.rawValue, count: 6) + "160")
        app.buttons["Done"].firstMatch.tap()
        app.buttons["save-workout"].tap()
        XCTAssertTrue(said("saved", in: app))
        XCTAssertTrue(app.staticTexts["160 kg × 5"].firstMatch.waitForExistence(timeout: 20))
        picture("74-edited")
        app.tabBars.buttons["Today"].tap()
        reach(app.buttons["all-workouts"], in: app)
        app.buttons["all-workouts"].tap()
        sleep(2)
        picture("75-workouts")
    }

    @MainActor func testStoriesAndPosts() throws {
        let app = try open()
        let story = app.buttons["story-marcus"]
        XCTAssertTrue(story.waitForExistence(timeout: 40))
        sleep(3)
        picture("90-stories")
        story.tap()
        XCTAssertTrue(app.buttons["Close"].waitForExistence(timeout: 20))
        sleep(2)
        picture("91-a-story")
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.8, dy: 0.5)).tap()  // the right side goes on to the next one
        sleep(2)
        picture("92-the-next")
        if app.buttons["Close"].exists { app.buttons["Close"].tap() }
        reach(app.buttons["news"], in: app)
        sleep(2)
        picture("93-from-friends")
        app.buttons["news"].tap()
        XCTAssertTrue(said("commented", in: app))
        sleep(1)
        picture("94-news")
        app.navigationBars.buttons.firstMatch.tap()
        app.buttons["all-posts"].tap()
        let talk = app.buttons.matching(NSPredicate(format: "label ENDSWITH ' comment'")).firstMatch
        XCTAssertTrue(talk.waitForExistence(timeout: 20))
        sleep(2)
        picture("95-posts")
        talk.tap()
        XCTAssertTrue(app.staticTexts["Comments"].waitForExistence(timeout: 20))
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Fire'")).firstMatch.tap()
        let box = app.descendants(matching: .any)["say"].firstMatch
        box.tap()
        box.typeText("Respect")
        app.buttons["send"].tap()
        XCTAssertTrue(app.staticTexts["Respect"].firstMatch.waitForExistence(timeout: 20))
        sleep(1)
        picture("96-a-post")
    }

    /// A record offers itself to your friends, and nothing is shared until you say so.
    @MainActor func testSharingARecord() throws {
        let app = try open()
        app.tabBars.buttons["Log"].tap()
        let row = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Overhead press'")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 30))
        reach(row, in: app)
        row.tap()
        XCTAssertTrue(app.buttons["log-set"].waitForExistence(timeout: 20))
        for _ in 0..<6 { app.buttons["More weight"].tap() }
        app.buttons["log-set"].tap()
        XCTAssertTrue(app.buttons["Log another set"].waitForExistence(timeout: 20))
        app.buttons["Done"].firstMatch.tap()
        app.tabBars.buttons["Today"].tap()
        let share = app.buttons["share-record"]
        XCTAssertTrue(share.waitForExistence(timeout: 30))
        sleep(1)
        picture("97-share-a-record")
        share.tap()
        XCTAssertTrue(said("Shared with your friends", in: app))
    }

    @MainActor func testFriends() throws {
        let app = try open()
        let rival = app.buttons["rival-marcus"]
        XCTAssertTrue(app.buttons["streak"].waitForExistence(timeout: 30))
        XCTAssertTrue(rival.waitForExistence(timeout: 40))
        reach(rival, in: app)
        sleep(1)
        picture("100-against-friends")
        rival.tap()
        XCTAssertTrue(app.staticTexts["Lift by lift"].waitForExistence(timeout: 20))
        sleep(2)
        picture("101-head-to-head")
        reach(app.staticTexts["Lift by lift"], in: app)
        app.swipeUp()
        sleep(1)
        picture("102-lifts")
        reach(app.staticTexts["Progress"], in: app)
        app.swipeUp()
        sleep(1)
        picture("103-progress")
        reach(app.staticTexts["Last 2 weeks"], in: app)
        sleep(1)
        picture("104-two-weeks")
        reach(app.staticTexts["marcus's records"], in: app)
        app.swipeUp()
        sleep(1)
        picture("105-records")

        app.tabBars.buttons["You"].tap()
        reach(app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Friends'")).firstMatch, in: app)
        picture("106-you")
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Friends'")).firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Shared with you"].waitForExistence(timeout: 20))
        sleep(2)
        picture("107-friends")
        let name = app.textFields["friend-name"]
        reach(name, in: app)
        name.tap()
        name.typeText("nobody-here\n")
        sleep(2)
        picture("108-share")
    }

    /// Last of the ones about friends, because it deletes everything you've shared.
    @MainActor func testTurningPostsOffAndOn() throws {
        let app = try open()
        app.tabBars.buttons["You"].tap()
        let friends = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Friends'")).firstMatch
        reach(friends, in: app)
        friends.tap()
        let off = app.buttons["Turn off"].firstMatch
        XCTAssertTrue(app.staticTexts["Shared with you"].waitForExistence(timeout: 20))
        reach(off, in: app)
        sleep(1)
        picture("109-turn-off")
        off.tap()
        app.buttons["Turn off"].firstMatch.tap()
        let on = app.buttons["Turn on"].firstMatch
        XCTAssertTrue(on.waitForExistence(timeout: 20))
        on.tap()
        let agree = app.switches["agree"]
        XCTAssertTrue(agree.waitForExistence(timeout: 20))
        (agree.switches.firstMatch.exists ? agree.switches.firstMatch : agree).tap()
        sleep(1)
        picture("110-join")
        app.buttons["turn-on"].tap()
        XCTAssertTrue(said("Stories and posts are on", in: app))
    }

    @MainActor func testPhotos() throws {
        let app = try open()
        XCTAssertTrue(app.buttons["streak"].waitForExistence(timeout: 30))
        app.buttons["make-photo"].tap()
        let share = app.buttons["share-photo"]
        XCTAssertTrue(share.waitForExistence(timeout: 20))
        sleep(5)
        picture("120-photo")
        app.buttons["style-manga"].tap()
        sleep(2)
        picture("121-manga")
        app.buttons["backdrop-gym-neon"].tap()
        app.buttons["style-brush"].tap()
        app.buttons["Story"].firstMatch.tap()
        sleep(2)
        let photo = app.descendants(matching: .any)["photo"].firstMatch
        photo.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).press(forDuration: 0.1, thenDragTo: photo.coordinate(withNormalizedOffset: CGVector(dx: 0.45, dy: 0.6)))
        sleep(2)
        picture("122-brush-story")
        app.buttons["words"].tap()
        let spotter = app.textFields["spotter"]
        XCTAssertTrue(spotter.waitForExistence(timeout: 10))
        sleep(1)
        picture("123-words")
        spotter.tap()
        spotter.typeText("Marcus\n")
        app.navigationBars.buttons["Done"].tap()
        app.buttons["camera"].tap()
        allow()
        XCTAssertTrue(said("no camera here", in: app))
        picture("124-no-camera")
        app.buttons["save-photo"].tap()
        allow()
        XCTAssertTrue(said("Saved to your photos", in: app))
        share.tap()
        XCTAssertTrue(app.buttons["share-in-app"].waitForExistence(timeout: 20))
        sleep(1)
        picture("125-share")
        app.buttons["share-in-app"].tap()
        XCTAssertTrue(said("Shared to your story and posts", in: app))
        sleep(3)
        picture("126-shared")
        app.tabBars.buttons["Food"].tap()
        XCTAssertTrue(app.buttons["photo-lunch"].waitForExistence(timeout: 20))
        reach(app.buttons["photo-lunch"], in: app)
        app.buttons["photo-lunch"].tap()
        XCTAssertTrue(app.buttons["share-photo"].waitForExistence(timeout: 20))
        sleep(4)
        picture("127-meal")
        app.buttons["close-photo"].tap()
        sleep(1)
        picture("128-back")
    }

    /// Downloads the real scanner from the test copy, and scans a photo of an apple.
    @MainActor func testScanner() throws {
        let app = try open(scan: "/static/img/meals/apple.webp")
        app.tabBars.buttons["Food"].tap()
        XCTAssertTrue(app.buttons["scan-food"].waitForExistence(timeout: 30))
        app.buttons["scan-food"].tap()
        XCTAssertTrue(app.buttons["choose-photo"].waitForExistence(timeout: 20))
        sleep(2)
        picture("130-scanner")
        let apple = app.buttons["guess-apple"]
        XCTAssertTrue(apple.waitForExistence(timeout: 180))
        sleep(2)
        picture("131-guesses")
        let photo = app.descendants(matching: .any)["scan-photo"].firstMatch
        photo.coordinate(withNormalizedOffset: CGVector(dx: 0.45, dy: 0.55)).tap()
        XCTAssertTrue(app.buttons["Whole photo"].waitForExistence(timeout: 90))
        sleep(2)
        picture("132-closer")
        app.buttons["Whole photo"].tap()
        reach(apple, in: app)
        apple.tap()
        XCTAssertTrue(app.buttons["add-food"].waitForExistence(timeout: 20))
        app.buttons["add-food"].tap()
        XCTAssertTrue(app.buttons["share-meal"].waitForExistence(timeout: 20))
        sleep(1)
        picture("133-added")
        reach(app.buttons["share-meal"], in: app)
        app.buttons["share-meal"].tap()
        XCTAssertTrue(app.buttons["share-photo"].waitForExistence(timeout: 20))
        sleep(4)
        picture("134-on-a-photo")
    }

    // TEMPORARY: does it ever get stuck?
    @MainActor func testOverAndOver() throws {
        for round in 0..<10 {
            let app = try open()
            XCTAssertTrue(app.buttons["streak"].waitForExistence(timeout: 60), "round \(round): Today")
            if round == 5 {
                app.buttons["plan-Bench press"].tap()
                XCTAssertTrue(app.buttons["log-set"].waitForExistence(timeout: 20), "round \(round): logging")
                app.buttons["log-set"].tap()
                allow()
                app.buttons["Done"].firstMatch.tap()
            }
            app.tabBars.buttons["Progress"].tap()
            let lift = app.buttons.matching(NSPredicate(format: "label CONTAINS 'Est. max'")).firstMatch
            XCTAssertTrue(lift.waitForExistence(timeout: 40), "round \(round): Progress")
            app.tabBars.buttons["Log"].tap()
            let search = app.searchFields.firstMatch
            XCTAssertTrue(search.waitForExistence(timeout: 20), "round \(round): Log")
            search.tap()
            search.typeText("cable cur")
            app.buttons.matching(NSPredicate(format: "label IN {'close', 'Close', 'Cancel'}")).firstMatch.tap()
            app.tabBars.buttons["Progress"].tap()
            XCTAssertTrue(lift.waitForExistence(timeout: 40), "round \(round): Progress again")
            lift.tap()
            XCTAssertTrue(app.staticTexts["Next workout"].waitForExistence(timeout: 30), "round \(round): a lift")
            print("ROUND \(round) done")
        }
    }

    @MainActor func testFinder() throws {
        let app = try open()
        app.tabBars.buttons["Log"].tap()
        XCTAssertTrue(app.buttons["filter"].waitForExistence(timeout: 30))
        app.buttons["filter"].tap()
        XCTAssertTrue(app.buttons["show-exercises"].waitForExistence(timeout: 10))
        app.buttons["Chest"].firstMatch.tap()
        sleep(1)
        picture("79-body")
        reach(app.buttons["Cable"].firstMatch, in: app)  // the big button at the bottom covers it until you scroll
        app.buttons["Cable"].firstMatch.tap()
        sleep(1)
        picture("80-finder")
        app.buttons["show-exercises"].tap()
        sleep(3)
        picture("81-found")
        app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'How to do'")).firstMatch.tap()
        XCTAssertTrue(app.staticTexts["How to do it"].waitForExistence(timeout: 20))
        reach(app.staticTexts["Similar exercises"], in: app)
        sleep(2)
        picture("82-muscles")
        app.buttons["Log it"].tap()
        XCTAssertTrue(app.buttons["log-set"].waitForExistence(timeout: 10))
        sleep(1)
        picture("83-log-it")
    }

    @MainActor func testCardioPlanAndGuide() throws {
        let app = try open()
        app.tabBars.buttons["Log"].tap()
        app.buttons["cardio"].firstMatch.tap()
        XCTAssertTrue(app.buttons["machine-treadmill"].waitForExistence(timeout: 20))
        sleep(3)
        picture("30-cardio")
        app.buttons["machine-treadmill"].tap()
        XCTAssertTrue(app.buttons["log-cardio"].waitForExistence(timeout: 20))
        app.buttons["More speed"].tap()
        app.buttons["More speed"].tap()
        app.buttons["More incline"].tap()
        sleep(1)
        picture("31-treadmill")
        app.buttons["log-cardio"].tap()
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS '30 min, 8.5 km/h'")).firstMatch.waitForExistence(timeout: 20))
        picture("32-cardio-logged")

        sleep(5)  // the good news at the top covers the button for a few seconds
        app.tabBars.buttons["Today"].tap()
        app.buttons["Weekly plan"].firstMatch.tap()
        let day = app.buttons["day-6"]
        XCTAssertTrue(day.waitForExistence(timeout: 20))
        sleep(1)
        picture("33-week")
        day.tap()
        XCTAssertTrue(app.buttons["Shoulders"].waitForExistence(timeout: 10))
        app.buttons["Shoulders"].tap()
        sleep(3)
        picture("34-day")
        app.buttons["save-day"].tap()
        XCTAssertTrue(app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'shoulders'")).firstMatch.waitForExistence(timeout: 20))
        sleep(2)
        picture("35-saved")
        app.navigationBars.buttons.firstMatch.tap()

        XCTAssertTrue(app.buttons["plan-Triceps pushdown"].waitForExistence(timeout: 15))
        app.buttons["plan-Triceps pushdown"].tap()
        app.buttons["guide"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["How to do it"].waitForExistence(timeout: 20))
        sleep(4)
        picture("36-guide")
    }

    @MainActor func testLogASet() throws {
        let app = try open()
        let bench = app.buttons["plan-Bench press"]
        XCTAssertTrue(bench.waitForExistence(timeout: 30))
        sleep(2)
        picture("2-today")
        bench.tap()
        XCTAssertTrue(app.buttons["log-set"].waitForExistence(timeout: 10))
        app.buttons["More weight"].firstMatch.tap()
        app.buttons["More weight"].firstMatch.tap()
        sleep(1)
        picture("3-log")
        app.buttons["log-set"].tap()
        allow()
        XCTAssertTrue(app.buttons["Log another set"].waitForExistence(timeout: 10))
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Delete'")).firstMatch.waitForExistence(timeout: 20), "the website has it")
        picture("4-logged")
        app.buttons["More sets"].tap()
        app.buttons["More sets"].tap()
        XCTAssertEqual(app.buttons["log-set"].label, "Log 3 sets")
        picture("4b-three-at-once")
        app.buttons["Fewer sets"].tap()
        app.buttons["Fewer sets"].tap()
        app.buttons["Done"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["1 of 3 done"].waitForExistence(timeout: 10))
        sleep(1)
        picture("5-resting")

        XCUIDevice.shared.press(.home)
        sleep(6)
        picture("6-island")
        XCUIDevice.shared.perform(NSSelectorFromString("pressLockButton"))
        sleep(2)
        XCUIDevice.shared.perform(NSSelectorFromString("pressLockButton"))
        sleep(3)
        picture("6b-lock-screen")
        XCUIDevice.shared.press(.home)
        sleep(2)
        app.activate()

        app.tabBars.buttons["Log"].tap()
        XCTAssertTrue(app.searchFields.firstMatch.waitForExistence(timeout: 10))
        sleep(4)
        picture("7-exercises")
        app.searchFields.firstMatch.tap()
        app.searchFields.firstMatch.typeText("cable cur")
        sleep(2)
        picture("8-search")
        app.buttons.matching(NSPredicate(format: "label IN {'close', 'Close', 'Cancel'}")).firstMatch.tap()

        app.tabBars.buttons["Progress"].tap()
        let lift = app.buttons.matching(NSPredicate(format: "label CONTAINS 'Est. max'")).firstMatch
        XCTAssertTrue(lift.waitForExistence(timeout: 15))
        sleep(2)
        picture("9-progress")
        lift.tap()
        sleep(2)
        picture("10-lift")

        // The rest timer mustn't cover what's fixed to the bottom of a page.
        app.tabBars.buttons["You"].tap()
        app.buttons["details"].tap()
        let save = app.buttons["save-details"], resting = app.descendants(matching: .any)["rest-bar"].firstMatch
        XCTAssertTrue(save.waitForExistence(timeout: 20))
        sleep(1)
        picture("10b-resting-over-a-page")
        XCTAssertTrue(resting.exists)
        XCTAssertLessThanOrEqual(save.frame.maxY, resting.frame.minY)
        app.navigationBars.buttons.firstMatch.tap()
        sleep(2)
        picture("11-you")
        let health = app.switches.matching(NSPredicate(format: "label CONTAINS 'Apple Health'")).firstMatch
        if health.waitForExistence(timeout: 5) {
            health.switches.firstMatch.tap()
            let all = app.staticTexts["Turn On All"].firstMatch
            if all.waitForExistence(timeout: 12) {
                all.tap()
                picture("11b-health")
                app.buttons["Allow"].firstMatch.tap()
                sleep(3)
            }
            picture("11c-health-on")
        }

        app.tabBars.buttons["Today"].tap()
        reach(app.buttons["Finish workout"].firstMatch, in: app)
        app.buttons["Finish workout"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Workout done"].waitForExistence(timeout: 10))
        sleep(1)
        picture("12-finish")
    }
}
