#if os(iOS)
import ActivityKit
import AppIntents
import Foundation

/// The rest timer on the Lock Screen and in the Dynamic Island.
struct RestAttributes: ActivityAttributes {
    struct ContentState: Codable, Hashable {
        var started: Date
        var ends: Date
        var exercise: String
    }
}

/// The buttons on the Lock Screen timer. They run inside the app, without opening it.
struct MoreRest: LiveActivityIntent {
    static let title: LocalizedStringResource = "Rest 30 seconds longer"
    static let isDiscoverable = false

    @MainActor func perform() async throws -> some IntentResult {
        RestControl.add(30)
        return .result()
    }
}

struct EndRest: LiveActivityIntent {
    static let title: LocalizedStringResource = "Stop the rest timer"
    static let isDiscoverable = false

    @MainActor func perform() async throws -> some IntentResult {
        RestControl.stop()
        return .result()
    }
}

/// Filled in by the app, which is where the buttons run.
@MainActor
enum RestControl {
    static var add: (Double) -> Void = { _ in }
    static var stop: () -> Void = {}
}
#endif
