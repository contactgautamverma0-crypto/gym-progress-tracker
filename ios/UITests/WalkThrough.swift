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
