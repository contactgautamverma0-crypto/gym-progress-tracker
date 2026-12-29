import Foundation

// What the website sends about you. See gym_tracker/api_you.py.

struct BadgeList: Codable, Hashable {
    struct Group: Codable, Hashable, Identifiable {
        var key: String
        var name: String
        var about: String
        var badges: [Badge]
        var id: String { key }
        var earned: Int { badges.filter { $0.earned != nil }.count }
    }

    var earned: Int
    var total: Int
    /// The ones you're closest to, by id.
    var next: [String]
    var groups: [Group]

    var all: [Badge] { groups.flatMap(\.badges) }
    var latest: Badge? { all.filter { $0.earned != nil }.max { ($0.earned ?? "", $0.tier) < ($1.earned ?? "", $1.tier) } }
}

struct StreakDetail: Codable, Hashable {
    struct Cell: Codable, Hashable, Identifiable {
        var day: String
        /// trained, rest, off or future.
        var kind: String
        var id: String { day }
    }

    var days: Int
    var best: Int
    var state: String
    var headline: String
    var message: String
    var since: String?
    var next: Int?
    var weeks: Int
    var workouts: Int
    var restDays: Int
    var milestones: [Int]
    var badges: [Badge]
    /// Weeks from Monday to Sunday, oldest first.
    var calendar: [[Cell]]
}

/// What people like you usually lift, next to your best.
struct Usual: Codable, Hashable, Identifiable {
    var lift: String
    var name: String
    var low: Double
    var high: Double?
    var competitors: Double?
    var mine: Double?
    /// Below zero is still to go, above zero is past it.
    var gap: Double?
    var id: String { lift }
}

struct Averages: Codable, Hashable {
    struct Group: Codable, Hashable {
        var people: Int
        var value: Double
    }

    struct Row: Codable, Hashable, Identifiable {
        var id: Int
        var name: String
        var mine: Double
        var weight: Group?
        var height: Group?
        var time: Group?
        var everyone: Group?
    }

    struct People: Codable, Hashable {
        var everyone: Int
        var weight: Int?
        var height: Int?
        var time: Int?
    }

    var usual: [Usual]
    /// What to add before the usual lifts can show, like "age".
    var missing: [String]
    var underAge: Bool
    var time: String?
    var bodyweight: Double?
    var least: Int
    var people: People
    var lifts: [Row]
}

/// Your profile, your details and your account.
struct Me: Codable, Hashable {
    struct Details: Codable, Hashable {
        var bodyweight: Double?
        var heightFeet: Double?
        var heightInches: Double?
        var age: Double?
        var sex: String?
        var activity: String?
        var goal: String?
        var liftingYears: Double?
        var liftingMonths: Double?
        var inAverages: Bool
    }

    struct Choice: Codable, Hashable, Identifiable {
        var key: String
        var name: String
        var about: String
        var id: String { key }
    }

    struct Choices: Codable, Hashable {
        var sex: [Choice]
        var activity: [Choice]
        var goal: [Choice]
    }

    struct Logged: Codable, Hashable {
        var lifts: Int
        var workouts: Int
        var sets: Int
    }

    var username: String
    var picture: String?
    var plate: String
    var letter: String
    var email: String?
    var banner: String?
    var since: String
    var details: Details
    var choices: Choices
    var plan: FoodPlan?
    var underAge: Bool
    var logged: Logged
    /// Example workouts are in there.
    var sample: Bool
    /// Nothing's been logged yet, so examples can be added.
    var empty: Bool
}

/// One lift: where it stands, what to do next, and every workout with its sets.
struct LiftDetail: Codable, Hashable {
    struct Advice: Codable, Hashable {
        var headline: String
        var detail: String
        var weight: Double
        var reps: Int
    }

    struct Trend: Codable, Hashable {
        var value: String
        var unit: String
    }

    struct Session: Codable, Hashable, Identifiable {
        struct Item: Codable, Hashable, Identifiable {
            var id: Int
            var weight: Double
            var reps: Int
            var drop: Bool
            /// Seconds rested before it.
            var rest: Int?
        }

        var day: String
        var max: Double
        var best: Lifted
        var heaviest: Double
        var volume: Double
        var rest: Int?
        var record: Bool
        var sets: [Item]
        var id: String { day }
        var date: Date { Day.date(day) }
    }

    var id: Int
    var name: String
    var equipment: String
    var picture: String?
    var hasGuide: Bool
    var status: String
    var advice: Advice
    var best: Double
    var bestDay: String
    var trend: Trend?
    var volume: Double
    var sets: Int
    /// The next record to go for.
    var toBeat: Lifted?
    var usual: Usual?
    /// Newest first.
    var workouts: [Session]
}

/// A workout with some things changed, on its way to the website.
struct WorkoutEdit: Encodable {
    struct Exercise: Encodable {
        var id: Int
        var name: String
        var sets: [Item]
    }

    struct Item: Encodable {
        var id: Int
        var weight: Double
        var reps: Int
        var drop: Bool
        var delete: Bool
    }

    var day: String
    var exercises: [Exercise]
}

struct WorkoutEdited: Decodable {
    /// How many sets.
    var changed: Int
    var day: String
    /// Whether there's anything left of it.
    var left: Bool
    var badges: [String]
}

extension API {
    private struct Workouts: Decodable { var workouts: [WorkoutSummary] }

    func badges() async throws -> BadgeList { try await call("GET", "/badges") }
    func streak() async throws -> StreakDetail { try await call("GET", "/streak") }
    func averages() async throws -> Averages { try await call("GET", "/averages") }
    func lift(_ id: Int) async throws -> LiftDetail { try await call("GET", "/lifts/\(id)") }

    func set(equipment: String, for lift: Int) async throws {
        let _: Done = try await call("PUT", "/lifts/\(lift)/equipment", ["equipment": equipment])
    }

    func workouts(before day: String) async throws -> [WorkoutSummary] {
        let answer: Workouts = try await call("GET", "/workouts" + Self.query(["before": day]))
        return answer.workouts
    }

    func save(_ edit: WorkoutEdit, of day: String) async throws -> WorkoutEdited { try await call("PUT", "/workouts/\(day)", edit) }

    func me() async throws -> Me { try await call("GET", "/me") }
    func save(_ details: Me.Details) async throws -> Me { try await call("PUT", "/me/details", details) }

    enum Photo: String { case picture, banner }

    func save(_ jpeg: Data, as photo: Photo) async throws -> Me {
        try Self.read(try await bytes("PUT", "/me/\(photo.rawValue)", jpeg, type: "image/jpeg"))
    }

    func remove(_ photo: Photo) async throws -> Me { try await call("DELETE", "/me/\(photo.rawValue)") }
    func rename(to username: String) async throws -> Me { try await call("PUT", "/me/username", ["username": username]) }
    func signOutEverywhereElse() async throws { let _: Done = try await call("POST", "/me/sign-out-everywhere") }
    func deleteAccount(_ username: String) async throws { let _: Done = try await call("DELETE", "/me", ["username": username]) }
    func addSample() async throws { let _: Done = try await call("POST", "/sample") }
    func removeSample() async throws { let _: Done = try await call("DELETE", "/sample") }
}
