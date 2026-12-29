import CryptoKit
import Foundation

enum Problem: LocalizedError, Equatable {
    case signedOut
    case offline
    case said(String)

    var errorDescription: String? {
        switch self {
        case .signedOut: "You've been signed out. Sign in again."
        case .offline: "Can't reach Spot Me Bro. Check your connection."
        case .said(let words): words
        }
    }
}

/// The website's address for the app, with the key that says whose phone this is.
struct API: Sendable {
    static let website = URL(string: "https://gautamverma.pythonanywhere.com")!

    var server: URL
    var key: String?

    /// The live website, or a test copy when Xcode or a test asks for one.
    static var address: URL {
        #if DEBUG
        if let text = ProcessInfo.processInfo.environment["SPOT_SERVER"], let url = URL(string: text) { return url }
        #endif
        return website
    }

    private struct Trouble: Decodable { var error: String }

    func call<Answer: Decodable>(_ method: String, _ path: String, _ body: (any Encodable)? = nil) async throws -> Answer {
        try Self.read(try await bytes(method, path, try body.map { try JSONEncoder().encode($0) }))
    }

    static func read<Answer: Decodable>(_ data: Data) throws -> Answer {
        do {
            return try JSONDecoder().decode(Answer.self, from: data)
        } catch {
            throw Problem.said("This app is out of step with the website. Update it and try again.")
        }
    }

    /// What an address answers, as it is. For pictures and files, and for anything that isn't JSON on the way there.
    func bytes(_ method: String, _ path: String, _ body: Data? = nil, type: String = "application/json") async throws -> Data {
        guard let url = URL(string: "/api/v1" + path, relativeTo: server) else { throw Problem.offline }
        var request = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 20)
        request.httpMethod = method
        request.httpShouldHandleCookies = false
        request.setValue(String(TimeZone.current.secondsFromGMT() / 60), forHTTPHeaderField: "Utc-Offset")
        if let key { request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization") }
        if let body {
            request.httpBody = body
            request.setValue(type, forHTTPHeaderField: "Content-Type")
        }
        let data: Data, response: URLResponse
        do {
            (data, response) = try await URLSession.shared.data(for: request)
        } catch is CancellationError {
            throw CancellationError()
        } catch let error as URLError where error.code == .cancelled {
            throw CancellationError()
        } catch {
            throw Problem.offline
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        if status == 401 { throw Problem.signedOut }
        guard (200..<300).contains(status) else {
            // A server that's down or restarting isn't a problem with what was sent.
            if status >= 500 || status == 0 { throw Problem.offline }
            throw Problem.said((try? JSONDecoder().decode(Trouble.self, from: data))?.error ?? "That didn't work. Try again.")
        }
        return data
    }

    /// A query, with everything in it safe to send.
    static func query(_ items: [String: String?]) -> String {
        var parts = URLComponents()
        parts.queryItems = items.sorted { $0.key < $1.key }.compactMap { name, value in value.map { URLQueryItem(name: name, value: $0) } }
        // A plus means a space to the website, so a real one has to be written out.
        let text = (parts.percentEncodedQuery ?? "").replacingOccurrences(of: "+", with: "%2B")
        return text.isEmpty ? "" : "?" + text
    }

    // MARK: What it asks for

    /// An answer that only says it worked.
    struct Done: Decodable {}
    private struct ExerciseList: Decodable { var exercises: [Exercise] }
    private struct LiftList: Decodable { var lifts: [Lift] }

    func home(weekday: Int? = nil) async throws -> Home {
        try await call("GET", "/home" + (weekday.map { "?day=\($0)" } ?? ""))
    }

    func exercises() async throws -> [Exercise] {
        let answer: ExerciseList = try await call("GET", "/exercises")
        return answer.exercises
    }

    func lifts() async throws -> [Lift] {
        let answer: LiftList = try await call("GET", "/lifts")
        return answer.lifts
    }

    func workout(_ day: String) async throws -> WorkoutDetail { try await call("GET", "/workouts/\(day)") }

    func cardio() async throws -> CardioLog { try await call("GET", "/cardio") }

    /// What was filled in goes next to the machine's name, like {"kind": "treadmill", "minutes": 30, "speed": 10}.
    func log(cardio kind: String, id: String, answers: [String: Double]) async throws -> CardioAnswer {
        struct Sent: Encodable {
            var words: [String: String]
            var numbers: [String: Double]
            struct Key: CodingKey {
                var stringValue: String
                init(stringValue: String) { self.stringValue = stringValue }
                var intValue: Int? { nil }
                init?(intValue: Int) { nil }
            }
            func encode(to encoder: Encoder) throws {
                var box = encoder.container(keyedBy: Key.self)
                for (name, value) in words { try box.encode(value, forKey: Key(stringValue: name)) }
                for (name, value) in numbers { try box.encode(value, forKey: Key(stringValue: name)) }
            }
        }
        return try await call("POST", "/cardio", Sent(words: ["id": id, "kind": kind, "day": Day.text()], numbers: answers))
    }

    func delete(cardio id: Int) async throws { let _: Done = try await call("DELETE", "/cardio/\(id)") }

    func plan() async throws -> WeekPlan { try await call("GET", "/plan") }

    func save(_ day: WeekPlan.Day) async throws -> WeekPlan {
        try await call("PUT", "/plan/\(day.weekday)", ["parts": day.parts, "exercises": day.exercises, "cardio": day.cardio])
    }

    func reorder(_ order: [Int]) async throws -> WeekPlan { try await call("PUT", "/plan/order", ["order": order]) }

    func guide(_ name: String) async throws -> Guide {
        try await call("GET", "/guide" + Self.query(["name": name]))
    }

    func log(_ item: SetToSend) async throws -> SetAnswer { try await call("POST", "/sets", item) }

    func delete(set id: Int) async throws { let _: Done = try await call("DELETE", "/sets/\(id)") }

    func bodyweight(_ kg: Double) async throws { let _: Done = try await call("PUT", "/bodyweight", ["kg": kg]) }

    func signOut() async throws { let _: Done = try await call("DELETE", "/session") }

    func picture(_ path: String?) -> URL? { path.flatMap { URL(string: $0, relativeTo: server) } }
}

/// One go at signing in. The verifier never leaves the phone until the website's code comes back.
struct SignIn {
    static let scheme = "spotmebro"

    let verifier: String
    let state: String

    init() {
        verifier = Self.random(32)
        state = Self.random(24)
    }

    init(verifier: String, state: String) {
        self.verifier = verifier
        self.state = state
    }

    var challenge: String { Self.base64url(Data(SHA256.hash(data: Data(verifier.utf8)))) }

    func page(_ server: URL) -> URL {
        var parts = URLComponents(url: server.appendingPathComponent("app/connect"), resolvingAgainstBaseURL: true)!
        parts.queryItems = [URLQueryItem(name: "challenge", value: challenge), URLQueryItem(name: "state", value: state)]
        return parts.url!
    }

    /// The code from the address the website came back with, if it's an answer to this sign-in.
    func code(from url: URL) -> String? {
        let items = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        func value(_ name: String) -> String? { items.first { $0.name == name }?.value }
        guard url.scheme == Self.scheme, value("state") == state else { return nil }
        return value("code")
    }

    func finish(_ url: URL, server: URL, device: String) async throws -> String {
        struct Answer: Decodable { var key: String }
        guard let code = code(from: url) else { throw Problem.said("That sign-in didn't match. Try again.") }
        let answer: Answer = try await API(server: server).call(
            "POST", "/session", ["code": code, "verifier": verifier, "device": device])
        return answer.key
    }

    static func base64url(_ data: Data) -> String {
        data.base64EncodedString()
            .replacingOccurrences(of: "+", with: "-")
            .replacingOccurrences(of: "/", with: "_")
            .replacingOccurrences(of: "=", with: "")
    }

    private static func random(_ count: Int) -> String {
        var generator = SystemRandomNumberGenerator()
        return base64url(Data((0..<count).map { _ in UInt8.random(in: 0...255, using: &generator) }))
    }
}
