import SwiftUI
import WidgetKit
import XCTest

@testable import SpotMeBro

final class SpotTests: XCTestCase {
    private let home = """
        {"date": "2026-12-29", "user": {"username": "gautam", "bodyweight": 82},
         "streak": {"days": 6, "best": 9, "trainedToday": false, "deadline": "2027-01-01", "week": [true, false, false, false, false, false, false]},
         "plan": {"weekday": 1, "title": "Chest and triceps", "exercises": [
            {"name": "Bench press", "equipment": "barbell", "picture": null, "weight": 82.5, "reps": 8, "sets": 3, "last": {"weight": 80, "reps": 8}, "done": []},
            {"name": "Cable fly", "equipment": "other", "picture": null, "weight": null, "reps": null, "sets": 3, "last": null, "done": []}], "cardio": []},
         "week": [{"weekday": 1, "title": "Chest and triceps", "count": 2}, {"weekday": 3, "title": "Legs", "count": 5}],
         "today": [], "workouts": [], "badges": {"earned": 4, "total": 60}, "workoutCount": 12}
        """

    private func decoded() throws -> Home { try JSONDecoder().decode(Home.self, from: Data(home.utf8)) }

    // MARK: Signing in

    func testChallengeMatchesTheStandard() {
        // The example in RFC 7636, appendix B.
        let attempt = SignIn(verifier: "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk", state: "s")
        XCTAssertEqual(attempt.challenge, "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
    }

    func testOnlyTheAnswerToThisSignInCounts() {
        let attempt = SignIn(verifier: "v", state: "mine")
        XCTAssertEqual(attempt.code(from: URL(string: "spotmebro://connected?code=abc&state=mine")!), "abc")
        XCTAssertNil(attempt.code(from: URL(string: "spotmebro://connected?code=abc&state=other")!))
        XCTAssertNil(attempt.code(from: URL(string: "https://connected?code=abc&state=mine")!))
        XCTAssertNotEqual(SignIn().verifier, SignIn().verifier)
        XCTAssertEqual(SignIn().challenge.count, 43)
    }

    func testTheSignInPage() {
        let page = SignIn(verifier: "v", state: "mine").page(URL(string: "https://example.com")!)
        XCTAssertEqual(page.path(), "/app/connect")
        XCTAssertTrue(page.query()!.contains("state=mine"))
    }

    // MARK: Days

    func testDays() {
        XCTAssertEqual(Day.weekday(Day.date("2026-12-28")), 0)
        XCTAssertEqual(Day.weekday(Day.date("2027-01-03")), 6)
        XCTAssertEqual(Day.text(Day.date("2026-03-09")), "2026-03-09")
        XCTAssertEqual(Day.words("2026-12-29", now: Day.date("2026-12-29")), "Today")
        XCTAssertEqual(Day.words("2026-12-31", now: Day.date("2027-01-01")), "Yesterday")
    }

    func testNumbers() {
        XCTAssertEqual(82.5.plain, "82.5")
        XCTAssertEqual(80.0.plain, "80")
        XCTAssertEqual(1000.0.plain, "1000")
        XCTAssertEqual(plural(1, "set"), "1 set")
    }

    // MARK: Logging

    func testASetShowsBeforeItsSent() throws {
        var home = try decoded()
        let item = SetToSend(exercise: "bench press", day: "2026-12-29", weight: 85, reps: 6, drops: [Lifted(weight: 60, reps: 8)])
        Gym.add(item, to: &home)
        XCTAssertEqual(home.today.first?.sets.map(\.weight), [85, 60])
        XCTAssertEqual(home.plan?.exercises[0].done.count, 2)
        XCTAssertEqual(home.plan?.done, 1)
        XCTAssertTrue(home.streak.trainedToday && home.streak.week[1])
        XCTAssertTrue(home.today[0].sets.allSatisfy { $0.id < 0 })
        Gym.add(item, to: &home)
        XCTAssertEqual(home.today[0].sets.count, 2, "the same set isn't shown twice")
        Gym.add(SetToSend(exercise: "Row", day: "2026-12-28", weight: 50, reps: 5), to: &home)
        XCTAssertEqual(home.today.count, 1, "yesterday's set isn't today's")
    }

    @MainActor func testWithNoSignalTheSetWaits() async {
        Shelf.empty()
        let gym = Gym(server: URL(string: "http://localhost:1")!, key: "nope")
        await gym.log(SetToSend(exercise: "Row", day: Day.text(), weight: 50, reps: 5))
        XCTAssertEqual(gym.outbox.count, 1)
        XCTAssertNotNil(gym.started)
        let again = Gym(server: URL(string: "http://localhost:1")!, key: "nope")
        XCTAssertEqual(again.outbox.map(\.exercise), ["Row"], "it's still there after the app closes")
        XCTAssertEqual(again.outbox, gym.outbox, "and has the same id, so it can only be logged once")
        Shelf.empty()
    }

    // MARK: Finding an exercise

    func testSearch() {
        func item(_ name: String, _ group: String, words: String = "", yours: Bool = false) -> Exercise {
            Exercise(name: name, equipment: "barbell", group: group, words: words, yours: yours)
        }
        let all = [item("Incline bench press", "Chest", yours: true), item("Bench press", "Chest", words: "flat bench"), item("Barbell row", "Back")]
        XCTAssertEqual(ExercisesView.matching(all, "bench", group: nil).map(\.name), ["Bench press", "Incline bench press"])
        XCTAssertEqual(ExercisesView.matching(all, "press inc", group: nil).map(\.name), ["Incline bench press"])
        XCTAssertEqual(ExercisesView.matching(all, "", group: "Yours").count, 1)
        XCTAssertEqual(ExercisesView.matching(all, "zzz", group: nil).count, 0)
    }

    // MARK: The plan

    func testDraggingADay() {
        XCTAssertEqual(WeekPlan.order(moving: [0], to: 3), [1, 2, 0, 3, 4, 5, 6], "Monday's workout to Wednesday")
        XCTAssertEqual(WeekPlan.order(moving: [6], to: 0), [6, 0, 1, 2, 3, 4, 5])
        XCTAssertEqual(WeekPlan.order(moving: [2], to: 2), Array(0..<7))
        XCTAssertEqual(WeekPlan.order(moving: [0], to: 7), [1, 2, 3, 4, 5, 6, 0])
    }

    // MARK: Widgets

    func testTheWidgetIsRightEachDay() throws {
        let home = try decoded()
        let tuesday = Glance(home, on: Day.date("2026-12-29"))
        XCTAssertEqual([tuesday.title, tuesday.next], ["Chest and triceps", "Bench press"])
        XCTAssertEqual(tuesday.streak, 6)
        XCTAssertNil(Glance(home, on: Day.date("2026-12-30")).title, "a rest day")
        let thursday = Glance(home, on: Day.date("2026-12-31"))
        XCTAssertEqual(thursday.title, "Legs")
        XCTAssertEqual([thursday.done, thursday.total], [0, 5])
        XCTAssertEqual(thursday.week, home.streak.week)
        XCTAssertEqual(Glance(home, on: Day.date("2027-01-01")).streak, 6)
        let late = Glance(home, on: Day.date("2027-01-04"))
        XCTAssertEqual(late.streak, 0, "the last day to train has gone")
        XCTAssertEqual(late.week, Array(repeating: false, count: 7), "a new week")
        XCTAssertFalse(Glance(nil, on: .now).signedIn)
    }

    @MainActor func testDrawTheWidgets() throws {
        let small = CGSize(width: 170, height: 170), wide = CGSize(width: 364, height: 170)
        func drawn(_ view: some View, _ size: CGSize) -> some View {
            view.padding(16).frame(width: size.width, height: size.height)
                .background(Theme.background, in: .rect(cornerRadius: 24))
        }
        let all = VStack(spacing: 18) {
            HStack(spacing: 24) {
                drawn(TodayGlance(glance: .sample, family: .systemSmall), small)
                drawn(StreakGlance(glance: .sample, family: .systemSmall), small)
            }
            drawn(TodayGlance(glance: .sample, family: .systemMedium), wide)
            drawn(TodayGlance(glance: Glance(nil, on: .now), family: .systemMedium), wide)
        }
        .padding(24).background(Color.gray)
        let renderer = ImageRenderer(content: all)
        renderer.scale = 3
        let shot = XCTAttachment(image: try XCTUnwrap(renderer.uiImage))
        shot.name = "20-widgets"
        shot.lifetime = .keepAlways
        add(shot)
    }

    // MARK: Resting

    @MainActor func testRest() {
        let rest = Rest(), start = Date(timeIntervalSince1970: 1_000_000)
        rest.length = 90
        rest.start(after: "Row", now: start)
        XCTAssertEqual(rest.running?.ends, start.addingTimeInterval(90))
        rest.add(30, now: start)
        XCTAssertEqual(rest.running?.ends, start.addingTimeInterval(120))
        XCTAssertEqual(rest.rested(now: start.addingTimeInterval(100)), 100)
        rest.next(now: start.addingTimeInterval(100))
        XCTAssertNil(rest.running)
        XCTAssertEqual(rest.rested(now: start.addingTimeInterval(130)), 100, "the rest was 100 seconds, then you were lifting")
        XCTAssertNil(rest.rested(now: start.addingTimeInterval(9000)))
    }
}
