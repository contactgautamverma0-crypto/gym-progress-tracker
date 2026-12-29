import Foundation

// What the website sends for food. See gym_tracker/api_food.py.

/// A nutrient and how much of it there is. Nil means USDA has no value for it.
struct Nutrient: Codable, Hashable, Identifiable {
    var key: String
    var name: String
    var unit: String
    var group: String
    /// The US FDA daily value for adults.
    var daily: Double?
    var decimals: Int
    var amount: Double?
    var id: String { key }

    func times(_ share: Double) -> Nutrient {
        var more = self
        more.amount = amount.map { $0 * share }
        return more
    }

    var words: String {
        guard let amount else { return "–" }
        let places = decimals == 0 && amount > 0 && amount < 1 && unit != "kcal" ? 1 : decimals
        return amount.formatted(.number.precision(.fractionLength(places)).locale(Locale(identifier: "en_AU")))
    }
}

/// The daily target suggested for you, and how it was worked out.
struct FoodPlan: Codable, Hashable {
    var goal: String
    var resting: Int
    var used: Int
    var change: Int
    var underweight: Bool
    var inUse: Bool
    var kcal: Int
    var protein: Int
    var carbs: Int
    var fat: Int
}

struct FoodDay: Codable, Hashable {
    struct Weekday: Codable, Hashable, Identifiable {
        var day: String
        var kcal: Double
        /// How full its ring is, up to 1.
        var done: Double
        var over: Bool
        var id: String { day }
    }

    struct Entry: Codable, Hashable, Identifiable {
        var id: Int
        var food: String
        var dish: String?
        var name: String
        var picture: String
        var portion: String
        var scanned: Bool
        var kcal: Double
        var protein: Double
        var carbs: Double
        var fat: Double
    }

    struct Meal: Codable, Hashable, Identifiable {
        var key: String
        var name: String
        var entries: [Entry]
        var id: String { key }
        var kcal: Double { entries.reduce(0) { $0 + $1.kcal } }
    }

    var day: String
    var week: [Weekday]
    var cover: String
    var meals: [Meal]
    var totals: Macros
    var nutrients: [Nutrient]
    var missing: Bool
    var targets: Targets
    var plan: FoodPlan?
    var hint: String?

    var empty: Bool { meals.allSatisfy(\.entries.isEmpty) }
}

struct FoodHit: Codable, Hashable, Identifiable {
    var food: String
    var dish: String?
    var name: String
    var picture: String
    var portion: String
    var kcal: Double?
    var id: String { "\(food) \(dish ?? "")" }
}

struct FoodItem: Codable, Hashable {
    struct Portion: Codable, Hashable {
        var name: String
        var text: String
        var grams: Double
    }

    var food: String
    var dish: String?
    var name: String
    var usdaName: String
    var note: String
    var recipe: Bool
    var picture: String
    var credit: String?
    /// In 100 g of it.
    var nutrients: [Nutrient]
    var portions: [Portion]
    var portion: Int
    var count: Double
}

struct MealIdeas: Codable, Hashable {
    struct Want: Codable, Hashable, Identifiable {
        var key: String
        var name: String
        var id: String { key }
    }

    var ideas: [MealIdea]
    var wants: [Want]
}

struct MealIdea: Codable, Hashable, Identifiable {
    struct Item: Codable, Hashable {
        var food: String
        var dish: String?
        var name: String
        var picture: String
        var portion: String
        var kcal: Double
    }

    var slug: String
    var name: String
    var meal: String
    var about: String
    var card: String
    var photo: String
    var credit: String?
    var wants: [String]
    var kcal: Double
    var protein: Double
    var carbs: Double
    var fat: Double
    var items: [Item]
    var id: String { slug }
}

/// A food on its way to the log. Its id means it's only logged once, however often it's sent.
struct FoodToAdd: Encodable {
    var id = UUID().uuidString
    var food: String
    var dish: String?
    var scanned = false
    var day: String
    var meal: String
    /// Which portion and how many, or nil and just the grams.
    var portion: Int?
    var count: Double?
    var grams: Double?
}

struct FoodAdded: Decodable {
    var name: String
    var meal: String
    var kcal: Double

    var words: String { "Added \(name) to \(meal.lowercased()) (\(kcal.whole) kcal)" }
}

enum MealName {
    static let all = [("breakfast", "Breakfast"), ("lunch", "Lunch"), ("dinner", "Dinner"), ("snacks", "Snacks")]

    /// The meal people usually eat at this time. The website picks the same one.
    static func now(_ date: Date = .now) -> String {
        let time = Calendar.current.dateComponents([.hour, .minute], from: date)
        switch Double(time.hour ?? 0) + Double(time.minute ?? 0) / 60 {
        case ..<10.5: return "breakfast"
        case ..<14.5: return "lunch"
        case 17..<21.5: return "dinner"
        default: return "snacks"
        }
    }
}

extension API {
    private struct Hits: Decodable { var foods: [FoodHit] }

    func food(_ day: String?) async throws -> FoodDay { try await call("GET", "/food" + Self.query(["day": day])) }

    func foods(matching text: String) async throws -> [FoodHit] {
        let answer: Hits = try await call("GET", "/food/search" + Self.query(["q": text]))
        return answer.foods
    }

    func foodItem(_ food: String, dish: String?) async throws -> FoodItem {
        try await call("GET", "/food/item/\(food)" + Self.query(["dish": dish]))
    }

    func add(_ food: FoodToAdd) async throws -> FoodAdded { try await call("POST", "/food/entries", food) }

    func delete(food id: Int) async throws { let _: Done = try await call("DELETE", "/food/entries/\(id)") }

    func save(_ targets: Targets) async throws {
        struct Saved: Decodable { var targets: Targets }
        let _: Saved = try await call("PUT", "/food/targets", targets)
    }

    func useSuggestedTargets() async throws {
        struct Saved: Decodable { var targets: Targets }
        let _: Saved = try await call("PUT", "/food/targets", ["suggested": true])
    }

    func mealIdeas() async throws -> MealIdeas { try await call("GET", "/food/ideas") }

    func add(idea slug: String, id: String, day: String, meal: String) async throws -> FoodAdded {
        try await call("POST", "/food/ideas/\(slug)", ["id": id, "day": day, "meal": meal])
    }
}
