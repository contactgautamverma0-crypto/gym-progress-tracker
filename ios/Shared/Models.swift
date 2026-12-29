import Foundation

/// What the website sends the app. See gym_tracker/api.py.
struct Lifted: Codable, Hashable, Sendable {
    var weight: Double
    var reps: Int
}

struct LoggedSet: Codable, Hashable, Identifiable, Sendable {
    /// Below zero while it's still on its way to the website.
    var id: Int
    var weight: Double
    var reps: Int
    var drop: Bool
}

struct PlannedExercise: Codable, Hashable, Identifiable, Sendable {
    var name: String
    var equipment: String
    var picture: String?
    var weight: Double?
    var reps: Int?
    var sets: Int
    var last: Lifted?
    var done: [LoggedSet]
    var id: String { name }
}

struct PlannedCardio: Codable, Hashable, Identifiable, Sendable {
    var kind: String
    var name: String
    var done: Bool
    var id: String { kind }
}

struct PlanDay: Codable, Hashable, Sendable {
    /// 0 is Monday.
    var weekday: Int
    var title: String
    var exercises: [PlannedExercise]
    var cardio: [PlannedCardio]

    var total: Int { exercises.count + cardio.count }
    var done: Int { exercises.filter { !$0.done.isEmpty }.count + cardio.filter(\.done).count }
}

struct WeekDay: Codable, Hashable, Identifiable, Sendable {
    var weekday: Int
    var title: String
    var count: Int
    var id: Int { weekday }
}

struct Streak: Codable, Hashable, Sendable {
    var days: Int
    var best: Int
    var trainedToday: Bool
    var deadline: String?
    /// Monday to Sunday of this week.
    var week: [Bool]
}

struct LoggedExercise: Codable, Hashable, Identifiable, Sendable {
    var name: String
    var sets: [LoggedSet]
    var id: String { name }
}

struct WorkoutSummary: Codable, Hashable, Identifiable, Sendable {
    var day: String
    var title: String
    var exercises: [String]
    var sets: Int
    var heaviest: Double
    var records: Int
    var cardio: [String]
    var id: String { day }
}

struct Home: Codable, Hashable, Sendable {
    struct User: Codable, Hashable, Sendable {
        var username: String
        var bodyweight: Double?
    }

    struct Badges: Codable, Hashable, Sendable {
        var earned: Int
        var total: Int
    }

    var date: String
    var user: User
    var streak: Streak
    var plan: PlanDay?
    var week: [WeekDay]
    var today: [LoggedExercise]
    var workouts: [WorkoutSummary]
    var badges: Badges
    var workoutCount: Int
}

struct Exercise: Codable, Hashable, Identifiable, Sendable {
    var name: String
    var equipment: String
    var group: String
    var picture: String?
    var words: String
    var weight: Double?
    var reps: Int?
    var last: Lifted?
    var yours: Bool
    var id: String { name }
}

struct Lift: Codable, Hashable, Identifiable, Sendable {
    struct Point: Codable, Hashable, Identifiable, Sendable {
        var day: String
        var max: Double
        var weight: Double
        var reps: Int
        var record: Bool
        var id: String { day }
        var date: Date { Day.date(day) }
    }

    var name: String
    var group: String
    var picture: String?
    var best: Double
    var bestDay: String
    var heaviest: Lifted
    var points: [Point]
    var id: String { name }
}

struct WorkoutDetail: Codable, Hashable, Sendable {
    struct Entry: Codable, Hashable, Identifiable, Sendable {
        var name: String
        var picture: String?
        var record: Bool
        var sets: [LoggedSet]
        var id: String { name }
    }

    var day: String
    var exercises: [Entry]
}

/// A set on its way to the website. Its id means it's only ever logged once, however often it's sent.
struct SetToSend: Codable, Hashable, Identifiable, Sendable {
    var id = UUID().uuidString
    var exercise: String
    var day: String
    var weight: Double
    var reps: Int
    var rest: Int?
    var equipment: String?
    var drops: [Lifted] = []
}

struct SetAnswer: Codable, Hashable, Sendable {
    var exercise: String
    var sets: Int
    var max: Double
    var record: Bool
    var badges: [String]
    var streak: Int
}

/// Days travel as "2026-12-29", so a workout stays on its day whatever the time zone.
enum Day {
    private static let calendar = Calendar(identifier: .gregorian)

    static func text(_ date: Date = .now) -> String {
        let parts = calendar.dateComponents([.year, .month, .day], from: date)
        return String(format: "%04d-%02d-%02d", parts.year ?? 0, parts.month ?? 0, parts.day ?? 0)
    }

    static func date(_ text: String) -> Date {
        let parts = text.split(separator: "-").compactMap { Int($0) }
        guard parts.count == 3 else { return .distantPast }
        return calendar.date(from: DateComponents(year: parts[0], month: parts[1], day: parts[2], hour: 12)) ?? .distantPast
    }

    /// 0 is Monday.
    static func weekday(_ date: Date = .now) -> Int { (calendar.component(.weekday, from: date) + 5) % 7 }

    static func name(_ weekday: Int) -> String {
        ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][((weekday % 7) + 7) % 7]
    }

    /// "Today", "Yesterday" or "Mon 28 Dec".
    static func words(_ text: String, now: Date = .now) -> String {
        let when = date(text)
        if text == self.text(now) { return "Today" }
        if let before = calendar.date(byAdding: .day, value: -1, to: now), text == self.text(before) { return "Yesterday" }
        return when.formatted(.dateTime.weekday(.abbreviated).day().month(.abbreviated))
    }
}
