import XCTest

/// Uses the app the way you would, against a real copy of the website, and keeps a picture of each screen.
final class WalkThrough: XCTestCase {
    @MainActor private func picture(_ name: String) {
        let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    @MainActor private func open(key: Bool = true) throws -> XCUIApplication {
        let settings = ProcessInfo.processInfo.environment
        guard let server = settings["SPOT_SERVER"], let secret = settings["SPOT_KEY"] else {
            throw XCTSkip("Needs a test copy of the website. See ios/README.md.")
        }
        continueAfterFailure = false
        let app = XCUIApplication()
        app.launchEnvironment["SPOT_SERVER"] = server
        if key { app.launchEnvironment["SPOT_KEY"] = secret } else { app.launchEnvironment["SPOT_FRESH"] = "1" }
        app.launch()
        return app
    }

    @MainActor private func allow() {
        let button = XCUIApplication(bundleIdentifier: "com.apple.springboard").buttons["Allow"]
        if button.waitForExistence(timeout: 6) { button.tap() }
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
        if ask.waitForExistence(timeout: 10) { ask.tap() }
        let name = app.webViews.textFields.firstMatch
        if name.waitForExistence(timeout: 30) {
            name.tap()
            name.typeText("gautam\n")
        }
        let connect = app.webViews.buttons["Connect"]
        let there = connect.waitForExistence(timeout: 30)
        picture("1b-connect")
        XCTAssertTrue(there)
        connect.tap()
        let today = app.buttons["plan-Bench press"].waitForExistence(timeout: 30)
        picture("1c-signed-in")
        XCTAssertTrue(today)
    }

    /// Scrolls until something is on screen and can be tapped.
    @MainActor private func reach(_ item: XCUIElement, in app: XCUIApplication, up: Bool = true) {
        for _ in 0..<14 {
            if item.exists, item.isHittable, item.frame.maxY < app.frame.maxY - 120, item.frame.minY > 90 { return }
            let from = app.coordinate(withNormalizedOffset: CGVector(dx: 0.96, dy: up ? 0.7 : 0.35)), to = app.coordinate(withNormalizedOffset: CGVector(dx: 0.96, dy: up ? 0.35 : 0.7))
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
        reach(app.buttons["next-badge"], in: app)
        sleep(1)
        picture("51-today-rest")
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

    @MainActor func testFinder() throws {
        let app = try open()
        app.tabBars.buttons["Log"].tap()
        XCTAssertTrue(app.buttons["filter"].waitForExistence(timeout: 30))
        app.buttons["filter"].tap()
        XCTAssertTrue(app.buttons["show-exercises"].waitForExistence(timeout: 10))
        app.buttons["Chest"].firstMatch.tap()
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

        app.tabBars.buttons["You"].tap()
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
        app.swipeUp()
        app.buttons["Finish workout"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Workout done"].waitForExistence(timeout: 10))
        sleep(1)
        picture("12-finish")
    }
}
