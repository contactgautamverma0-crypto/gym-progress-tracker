import Foundation
import Observation

/// Your account on this device: what it shows, and what it still has to send.
@MainActor @Observable
final class Gym {
    struct Banner: Equatable {
        enum Kind { case good, record, problem }
        var kind: Kind
        var words: String
    }

    private(set) var key: String?
    private(set) var home: Home?
    private(set) var exercises: [Exercise] = []
    private(set) var lifts: [Lift]?
    private(set) var outbox: [SetToSend] = []
    private(set) var loading = false
    /// Goes up whenever something you've logged changes, so screens showing it know to look again.
    private(set) var edits = 0
    var banner: Banner?
    /// When this workout's first set was logged, for Apple Health.
    private(set) var started: Date?
    /// Which day of the plan is on show. Nil is today's.
    var weekday: Int?

    /// Told after anything changes that the widgets or the watch show.
    @ObservationIgnored var changed: () -> Void = {}
    /// Told about each new record, so the app can offer to share it.
    @ObservationIgnored var gotRecord: (SetAnswer, SetToSend) -> Void = { _, _ in }
    @ObservationIgnored private var sending = false

    let server: URL
    var api: API { API(server: server, key: key) }
    var signedIn: Bool { key != nil }

    init(server: URL = API.address, key: String? = nil) {
        self.server = server
        #if DEBUG
        if ProcessInfo.processInfo.environment["SPOT_FRESH"] != nil { Keychain.write(nil); Shelf.empty() }
        #endif
        self.key = key ?? Self.testKey ?? Keychain.read()
        guard self.key != nil else { return }
        home = Shelf.read("home")
        exercises = Shelf.read("exercises") ?? []
        lifts = Shelf.read("lifts")
        outbox = Shelf.read("outbox") ?? []
        started = Shelf.read("started")
    }

    private static var testKey: String? {
        #if DEBUG
        ProcessInfo.processInfo.environment["SPOT_KEY"]
        #else
        nil
        #endif
    }

    /// Signed in with a test's key, so there's nobody to show around.
    static var testing: Bool { testKey != nil }

    // MARK: Signing in and out

    func signIn(_ key: String) {
        if self.key != key { forget() }
        self.key = key
        Keychain.write(key)
        changed()
    }

    func signOut() async {
        let old = api
        forget()
        Keychain.write(nil)
        key = nil
        changed()
        try? await old.signOut()
    }

    private func forget() {
        Shelf.empty()
        home = nil
        lifts = nil
        exercises = []
        outbox = []
        started = nil
        weekday = nil
    }

    // MARK: Looking

    func refresh() async {
        guard signedIn else { return }
        loading = true
        defer { loading = false }
        await send()
        do {
            let fresh = try await api.home(weekday: weekday)
            take(fresh)
        } catch {
            meet(error)
        }
    }

    func show(weekday: Int?) async {
        self.weekday = weekday == Day.weekday() ? nil : weekday
        await refresh()
    }

    func loadExercises() async {
        do {
            exercises = try await api.exercises()
            Shelf.write("exercises", exercises)
        } catch {
            if exercises.isEmpty { meet(error) }
        }
    }

    func loadLifts() async {
        do {
            lifts = try await api.lifts()
            Shelf.write("lifts", lifts ?? [])
        } catch {
            meet(error)
        }
    }

    private func take(_ fresh: Home) {
        var fresh = fresh
        for item in outbox { Self.add(item, to: &fresh) }
        home = fresh
        if weekday == nil { Shelf.write("home", fresh) }
        changed()
    }

    /// Says what went wrong, and signs out if the key has stopped working.
    func meet(_ error: Error) {
        guard !(error is CancellationError) else { return }
        if error as? Problem == .signedOut {
            forget()
            Keychain.write(nil)
            key = nil
            changed()
        }
        banner = Banner(kind: .problem, words: error.localizedDescription)
    }

    /// Today's food changed on another screen.
    func show(food: Home.Food) {
        home?.food = food
        if weekday == nil, let home { Shelf.write("home", home) }
    }

    // MARK: Logging

    /// Shows the set straight away, then sends it. With no signal it waits, and goes when there is one.
    func log(_ item: SetToSend) async {
        if started == nil, item.day == Day.text() {
            started = .now
            Shelf.write("started", started)
        }
        outbox.append(item)
        Shelf.write("outbox", outbox)
        if var now = home {
            Self.add(item, to: &now)
            home = now
            if weekday == nil { Shelf.write("home", now) }
        }
        banner = nil
        changed()
        await send()
        if outbox.contains(where: { $0.id == item.id }) {
            if signedIn { banner = Banner(kind: .good, words: "Saved here. It'll send when you're back online.") }
        } else {
            edits += 1
            if let fresh = try? await api.home(weekday: weekday) { take(fresh) }
        }
    }

    /// Something was changed on another screen: look at everything again.
    func changedLog() async {
        edits += 1
        await refresh()
    }

    /// Sends what's waiting, oldest first. Stops at the first sign of no signal.
    func send() async {
        guard !sending, signedIn else { return }
        sending = true
        defer { sending = false }
        while let next = outbox.first {
            do {
                let answer = try await api.log(next)
                drop(next)
                celebrate(answer)
                if answer.record { gotRecord(answer, next) }
            } catch Problem.said(let words) {
                drop(next)  // it'll never be right, so trying again won't help
                banner = Banner(kind: .problem, words: "\(next.exercise): \(words)")
            } catch {
                if error as? Problem == .signedOut { meet(error) }
                return
            }
        }
    }

    private func drop(_ item: SetToSend) {
        outbox.removeAll { $0.id == item.id }
        Shelf.write("outbox", outbox)
    }

    private func celebrate(_ answer: SetAnswer) {
        if answer.record {
            banner = Banner(kind: .record, words: "New record on \(answer.exercise): estimated max \(answer.max.plain) kg")
        } else if let badge = answer.badges.first {
            banner = Banner(kind: .record, words: "Badge unlocked: \(badge)")
        }
    }

    func delete(_ item: LoggedSet) async {
        guard item.id > 0 else { return }
        do {
            try await api.delete(set: item.id)
        } catch {
            meet(error)
        }
        await changedLog()
    }

    /// Says something at the top of the screen.
    func say(_ words: String, _ kind: Banner.Kind = .good) { banner = Banner(kind: kind, words: words) }

    func use(bodyweight: Double) async {
        do {
            try await api.bodyweight(bodyweight)
            home?.user.bodyweight = bodyweight
            banner = Banner(kind: .good, words: "Your weight is now \(bodyweight.plain) kg")
        } catch {
            meet(error)
        }
    }

    func finishWorkout() {
        started = nil
        Shelf.write("started", started)
    }

    /// Puts a set that hasn't been sent yet where it'll be once it has.
    nonisolated static func add(_ item: SetToSend, to home: inout Home) {
        guard item.day == home.date else { return }
        let first = -abs(item.id.hashValue % 1_000_000_000) - 1
        let once = [(weight: item.weight, reps: item.reps, drop: false)] + item.drops.map { (weight: $0.weight, reps: $0.reps, drop: true) }
        let sets = (0..<max(1, item.sets ?? 1)).flatMap { _ in once }.enumerated().map {
            LoggedSet(id: first - 1_000_000_000 * $0.offset, weight: $0.element.weight, reps: $0.element.reps, drop: $0.element.drop)
        }
        let same: (String) -> Bool = { $0.caseInsensitiveCompare(item.exercise) == .orderedSame }
        if let at = home.today.firstIndex(where: { same($0.name) }) {
            guard !home.today[at].sets.contains(where: { $0.id == first }) else { return }
            home.today[at].sets += sets
        } else {
            home.today.append(LoggedExercise(name: item.exercise, sets: sets))
        }
        if let at = home.plan?.exercises.firstIndex(where: { same($0.name) }) {
            home.plan?.exercises[at].done += sets
        }
        if !home.streak.trainedToday {
            home.streak.trainedToday = true
            let today = Day.weekday(Day.date(home.date))
            if home.streak.week.indices.contains(today) { home.streak.week[today] = true }
        }
    }
}
