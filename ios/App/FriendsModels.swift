import Foundation

// What the website sends about friends, stories and posts. See gym_tracker/api_friends.py.

/// Someone's name and picture, or the colour and letter that stand in for one.
struct Person: Codable, Hashable, Identifiable {
    var username: String
    var picture: String?
    var plate: String
    var letter: String
    var demo: Bool
    var id: String { username }
}

struct Score: Codable, Hashable {
    /// Like "You're winning".
    var verdict: String
    /// Whether they've logged anything yet.
    var started: Bool
    var mine: Int
    var theirs: Int
}

struct Rival: Codable, Hashable, Identifiable {
    var person: Person
    var score: Score
    var id: String { person.username }
}

struct FriendList: Codable, Hashable {
    /// They share with you.
    struct Sharer: Codable, Hashable, Identifiable {
        var person: Person
        var since: String
        var score: Score?
        var id: String { person.username }
    }

    /// You share with them.
    struct Viewer: Codable, Hashable, Identifiable {
        var person: Person
        var since: String
        /// They share theirs with you as well.
        var both: Bool
        var id: String { person.username }
    }

    /// Stories and posts: "on", "ask", "no" or "young".
    var state: String
    var age: Int
    var username: String
    var theirs: [Sharer]
    var mine: [Viewer]
    var blocked: [Person]
}

/// A story or a post.
struct Post: Codable, Hashable, Identifiable {
    struct Record: Codable, Hashable {
        var name: String
        var best: String
        var gain: String
        var days: Int
        var picture: String?
    }

    var id: Int
    var person: Person
    var yours: Bool
    var story: Bool
    var title: String
    var caption: String
    /// Like "20 min ago".
    var when: String
    /// How long a story has to go.
    var left: String?
    var width: Int
    var height: Int
    var picture: String?
    var records: [Record]
    var counts: [String: Int]
    /// How you reacted.
    var mine: String?
    var comments: Int
    var seen: Bool
}

struct Comment: Codable, Hashable, Identifiable {
    var id: Int
    var person: Person
    var yours: Bool
    var canDelete: Bool
    var words: String
    var when: String
}

struct PostTalk: Codable, Hashable {
    var post: Post
    var comments: [Comment]
}

/// One person's stories.
struct Reel: Codable, Hashable, Identifiable {
    struct Item: Codable, Hashable, Identifiable {
        struct Viewer: Codable, Hashable, Identifiable {
            var person: Person
            var reaction: String?
            var id: String { person.username }
        }

        var post: Post
        var replies: [Comment]
        var viewers: [Viewer]
        var id: Int { post.id }
    }

    var person: Person
    var yours: Bool
    var seen: Bool
    var items: [Item]
    var id: String { person.username }
}

struct FeedHome: Codable, Hashable {
    var state: String
    var age: Int
    var friends: [String]
    var rivals: [Rival]
    /// People beyond the ones in ``rivals``.
    var more: Int
    /// They can see yours, but haven't shared theirs.
    var waiting: [String]
    var stories: [Reel]
    var posts: [Post]
    var news: Int
    var newsLine: String
}

struct FeedPage: Codable, Hashable {
    var posts: [Post]
    var more: Bool
    var friends: [String]
}

struct NewsItem: Codable, Hashable {
    var person: Person
    var post: Int
    var story: Bool
    var reaction: String?
    var words: String
    var when: String
    var new: Bool
}

/// Someone's profile the way their friends see it, and you against them.
struct Profile: Codable, Hashable {
    struct Record: Codable, Hashable, Identifiable {
        struct Entry: Codable, Hashable {
            var day: String
            var max: Double
            var weight: Double
            var reps: Int
        }

        var name: String
        var group: String
        var picture: String?
        var max: Double
        var best: Lifted
        var day: String
        var gain: Double
        var gainDays: Int
        /// Newest first, ending with the first workout.
        var history: [Entry]
        var id: String { name }
    }

    var person: Person
    var you: Bool
    var since: String
    var sharesBack: Bool?
    var banner: String?
    var records: [Record]
    var badges: [Badge]
    var badgeCount: Int
    var badgeTotal: Int
    var posts: [Post]
    var story: Bool
    var storySeen: Bool
    var versus: Versus?
    // Websites before 7.24 don't send these.
    var workoutCount: Int?
    var postCount: Int?
    var recordCount: Int?
}

struct Versus: Codable, Hashable {
    struct Tally: Codable, Hashable {
        var name: String
        var mine: Int
        var theirs: Int
    }

    /// One lift you both do.
    struct Duel: Codable, Hashable, Identifiable {
        struct Side: Codable, Hashable {
            var max: Double
            var best: Lifted
            var line: [Spot]
        }

        struct Spot: Codable, Hashable {
            var day: String
            var max: Double
            var date: Date { Day.date(day) }
        }

        var id: Int
        var name: String
        var picture: String?
        /// How far ahead you are, below zero when they are.
        var gap: Double
        var level: Bool
        /// The set that would put whoever's behind in front.
        var aim: Lifted?
        var mine: Side
        var theirs: Side
    }

    struct Pair: Codable, Hashable {
        var day: String
        var mine: Bool
        var theirs: Bool
    }

    var score: Score
    var tallies: [Tally]
    var duels: [Duel]
    /// Which lift to chart first.
    var chartFirst: Int
    var muscles: [Tally]
    /// The body part you're furthest ahead on, and the one they are.
    var ahead: Tally?
    var behind: Tally?
    var days: [Pair]
    var myBadges: Int
}

/// The four ways to react.
enum Reaction: String, CaseIterable, Identifiable {
    case strong, fire, clap, dead
    var id: Self { self }

    var emoji: String {
        switch self {
        case .strong: "💪"
        case .fire: "🔥"
        case .clap: "👏"
        case .dead: "💀"
        }
    }

    var name: String {
        switch self {
        case .strong: "Strong"
        case .fire: "Fire"
        case .clap: "Respect"
        case .dead: "Dead"
        }
    }
}

struct Reacted: Decodable {
    var mine: String?
    var counts: [String: Int]
}

/// "Divesh, Marcus and 3 more".
func listed(_ names: [String]) -> String {
    let shown = names.count > 4 ? names.prefix(3) + ["\(names.count - 3) more"] : names[...]
    guard let last = shown.last, shown.count > 1 else { return shown.first ?? "" }
    return shown.dropLast().joined(separator: ", ") + " and " + last
}

extension API {
    private struct News: Decodable { var news: [NewsItem] }
    private struct Stories: Decodable { var stories: [Reel] }
    private struct State: Decodable { var state: String }

    /// A username, safe to put in an address.
    private static func safe(_ name: String) -> String { name.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? name }

    func friends() async throws -> FriendList { try await call("GET", "/friends") }
    func share(with username: String) async throws -> FriendList { try await call("POST", "/friends", ["username": username]) }
    func stopSharing(with username: String) async throws -> FriendList { try await call("DELETE", "/friends/\(Self.safe(username))") }
    func remove(friend username: String) async throws -> FriendList { try await call("DELETE", "/friends/\(Self.safe(username))?theirs=1") }
    func block(_ username: String) async throws -> FriendList { try await call("PUT", "/people/\(Self.safe(username))/block") }
    func unblock(_ username: String) async throws -> FriendList { try await call("DELETE", "/people/\(Self.safe(username))/block") }
    func profile(_ username: String) async throws -> Profile { try await call("GET", "/people/\(Self.safe(username))") }

    func feedHome() async throws -> FeedHome { try await call("GET", "/feed/home") }

    func feed(by username: String?, before: Int?) async throws -> FeedPage {
        try await call("GET", "/feed" + Self.query(["by": username, "before": before.map(String.init)]))
    }

    /// Turn stories and posts on. The age is only sent if the website doesn't know it.
    func joinFeed(age: Int?, agree: Bool) async throws {
        struct Answer: Encodable {
            var answer = "yes"
            var age: Int?
            var agree: Bool
        }
        let _: State = try await call("POST", "/feed/join", Answer(age: age, agree: agree))
    }

    func declineFeed() async throws { let _: State = try await call("POST", "/feed/join", ["answer": "no"]) }
    func leaveFeed() async throws { let _: State = try await call("POST", "/feed/off") }

    func stories() async throws -> [Reel] {
        let answer: Stories = try await call("GET", "/stories")
        return answer.stories
    }

    func news() async throws -> [NewsItem] {
        let answer: News = try await call("GET", "/feed/news")
        return answer.news
    }

    func post(_ id: Int) async throws -> PostTalk { try await call("GET", "/posts/\(id)") }
    func delete(post id: Int) async throws { let _: Done = try await call("DELETE", "/posts/\(id)") }
    func react(_ kind: Reaction, to post: Int) async throws -> Reacted { try await call("POST", "/posts/\(post)/react", ["kind": kind.rawValue]) }
    func comment(_ words: String, on post: Int) async throws -> PostTalk { try await call("POST", "/posts/\(post)/comments", ["words": words]) }
    func delete(comment id: Int) async throws { let _: Done = try await call("DELETE", "/comments/\(id)") }
    func saw(story id: Int) async throws { let _: Done = try await call("POST", "/posts/\(id)/seen") }

    func share(records lifts: [Int]) async throws {
        struct Shared: Decodable { var id: Int }
        let _: Shared = try await call("POST", "/feed/records", ["lifts": lifts])
    }

    func report(_ kind: String, _ id: Int, reason: String, block: Bool) async throws {
        struct Report: Encodable {
            var kind: String
            var id: Int
            var reason: String
            var block: Bool
        }
        let _: Done = try await call("POST", "/report", Report(kind: kind, id: id, reason: reason, block: block))
    }
}
