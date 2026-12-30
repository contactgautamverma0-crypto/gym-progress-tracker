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
        var picture: String?
        var plate: String?
        var letter: String?
    }

    /// The lift that's most due, for a day without a plan.
    struct NextUp: Codable, Hashable, Sendable {
        var name: String
        var equipment: String
        var picture: String?
        var weight: Double
        var reps: Int
        var change: String
        var why: String
        var last: Lifted
        var lastDay: String
    }

    struct Muscles: Codable, Hashable, Sendable {
        struct Area: Codable, Hashable, Identifiable, Sendable {
            var key: String
            var name: String
            var sets: Int
            /// How bright it is on the body map, 0 to 4.
            var level: Int
            var id: String { key }
        }

        var areas: [Area]
        /// Exercises the library doesn't know, which can't be counted.
        var unknown: [String]
    }

    struct Food: Codable, Hashable, Sendable {
        var eaten: Macros
        var targets: Targets
    }

    struct Record: Codable, Hashable, Sendable {
        var id: Int
        var name: String
        var weight: Double
        var reps: Int
        var day: String
    }

    struct Volume: Codable, Hashable, Sendable {
        var week: Double
        /// The last eight weeks, each out of 100.
        var bars: [Double]
    }

    struct Badges: Codable, Hashable, Sendable {
        var earned: Int
        var total: Int
    }

    /// What people like you lift, or what to add to your details before that can show.
    struct Usually: Codable, Hashable, Sendable {
        var rows: [Usual]
        var missing: [String]
        var underAge: Bool
        var time: String?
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
    // These came later. An older copy of the website doesn't send them.
    var nextUp: NextUp?
    var muscles: Muscles?
    var food: Food?
    var record: Record?
    var volume: Volume?
    var nextBadge: Badge?
    var usual: Usually?
    var sample: Bool?
}

/// What people like you usually lift, next to your best.
struct Usual: Codable, Hashable, Identifiable, Sendable {
    var lift: String
    var name: String
    var low: Double
    var high: Double?
    var competitors: Double?
    var mine: Double?
    /// Below zero is still to go, above zero is past it.
    var gap: Double?
    var id: String { lift }

    var range: String {
        guard let high else { return "\(low.whole)+" }
        return low.rounded() == 0 ? "Up to \(high.whole)" : "\(low.whole)–\(high.whole)"
    }
}

struct Macros: Codable, Hashable, Sendable {
    var kcal: Double
    var protein: Double
    var carbs: Double
    var fat: Double
}

/// What you're aiming for in a day. Nil is just tracked.
struct Targets: Codable, Hashable, Sendable {
    var kcal: Int?
    var protein: Int?
    var carbs: Int?
    var fat: Int?
}

/// A badge, what's on its medal, and how far along it is.
struct Badge: Codable, Hashable, Identifiable, Sendable {
    var id: String
    var group: String
    var name: String
    var requirement: String
    /// 1 to 4, from bronze to elite.
    var tier: Int
    var metal: String
    var shape: String
    var emblem: String
    var label: String
    var unit: String
    /// The day you earned it.
    var earned: String?
    var percent: Double
    var note: String
    var needsBodyweight: Bool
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
    /// The equipment and the muscles, for finding one. Areas are the ones it's for, helps the ones that join in.
    var kind: String?
    var areas: [String]?
    var helps: [String]?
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

    var id: Int
    var name: String
    var equipment: String
    var group: String
    var picture: String?
    var best: Double
    var bestDay: String
    var heaviest: Lifted
    var points: [Point]
}

struct WorkoutDetail: Codable, Hashable, Identifiable, Sendable {
    struct Entry: Codable, Hashable, Identifiable, Sendable {
        var id: Int
        var name: String
        var picture: String?
        var record: Bool
        var sets: [LoggedSet]
    }

    var day: String
    var exercises: [Entry]
    var id: String { day }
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
    /// How many of them, when it's more than one.
    var sets: Int?
}

struct SetAnswer: Codable, Hashable, Sendable {
    var exercise: String
    /// The lift's own number, for sharing a record on it.
    var lift: Int?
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

    /// The same, to go in the middle of a sentence.
    static func inWords(_ text: String, now: Date = .now) -> String {
        let words = words(text, now: now)
        return ["Today", "Yesterday"].contains(words) ? words.lowercased() : words
    }

    static func add(_ days: Int, to text: String) -> String {
        self.text(calendar.date(byAdding: .day, value: days, to: date(text)) ?? date(text))
    }
}

// MARK: Cardio

struct CardioKind: Codable, Hashable, Identifiable, Sendable {
    struct Ask: Codable, Hashable, Identifiable, Sendable {
        var key: String
        var label: String
        var unit: String
        var least: Double
        var most: Double
        /// How much a press adds, or 0 for something you type.
        var step: Double
        var start: Double
        var whole: Bool
        var id: String { key }
    }

    var key: String
    var name: String
    var picture: String
    var asks: [Ask]
    /// What you set the machine to last time, and for how many minutes.
    var last: [String: Double]
    var id: String { key }
}

struct CardioSession: Codable, Hashable, Identifiable, Sendable {
    var id: Int
    var kind: String
    var name: String
    var day: String
    var words: String
    var more: String
}

struct CardioLog: Codable, Hashable, Sendable {
    struct Week: Codable, Hashable, Sendable {
        var minutes: Int
        var km: Double
    }

    var kinds: [CardioKind]
    var sessions: [CardioSession]
    var week: Week
}

struct CardioAnswer: Codable, Hashable, Sendable {
    var name: String
    var words: String
    var badges: [String]
}

// MARK: The weekly plan

struct WeekPlan: Codable, Hashable, Sendable {
    struct Day: Codable, Hashable, Identifiable, Sendable {
        /// 0 is Monday.
        var weekday: Int
        var title: String
        var parts: [String]
        var exercises: [String]
        var cardio: [String]
        var id: Int { weekday }
        var rest: Bool { exercises.isEmpty && cardio.isEmpty }
    }

    struct Option: Codable, Hashable, Identifiable, Sendable {
        var name: String
        var picture: String?
        var yours: Bool
        var id: String { name }
    }

    struct Part: Codable, Hashable, Identifiable, Sendable {
        var key: String
        var name: String
        var usual: Int
        var options: [Option]
        var id: String { key }
    }

    struct Machine: Codable, Hashable, Identifiable, Sendable {
        var key: String
        var name: String
        var id: String { key }
    }

    var days: [Day]
    var parts: [Part]
    var cardio: [Machine]

    /// Which old day each new day's workout comes from, after a drag in the list.
    static func order(moving from: IndexSet, to: Int) -> [Int] {
        var order = Array(0..<7)
        let moved = from.filter(order.indices.contains).map { order[$0] }
        let place = to - from.filter { $0 < to }.count
        order.removeAll(where: moved.contains)
        order.insert(contentsOf: moved, at: min(max(place, 0), order.count))
        return order
    }
}

/// How to do an exercise.
struct Guide: Codable, Hashable, Sendable {
    struct Picture: Codable, Hashable, Identifiable, Sendable {
        var label: String
        var url: String
        var id: String { url }
    }

    struct Other: Codable, Hashable, Identifiable, Sendable {
        var name: String
        var group: String
        var picture: String?
        var id: String { name }
    }

    var name: String
    var group: String
    var equipment: String
    /// How it's logged: with a barbell, dumbbells or something else.
    var logsAs: String?
    var picture: String?
    var related: [Other]?
    var areas: [String]?
    var helps: [String]?
    var summary: String
    var steps: [String]
    var tip: String
    var pictures: [Picture]
    var mainly: [String]
    var also: [String]
}
