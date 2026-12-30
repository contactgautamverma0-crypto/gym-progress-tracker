import Foundation
import Observation

/// The rest timer. It starts when you log a set, and remembers how long you really rested for the next one.
@MainActor @Observable
final class Rest {
    struct Running: Codable, Equatable {
        var started: Date
        var ends: Date
        var exercise: String
    }

    static let choices = [60, 90, 120, 180, 240]
    static let longest = 3600

    private(set) var running: Running?
    /// How long the last rest was, when it was stopped before the next set was logged.
    @ObservationIgnored private var kept: (seconds: Int, at: Date)?
    var length: Int {
        didSet { UserDefaults.standard.set(length, forKey: "rest-length") }
    }

    /// Told when it starts, changes or stops, for the notification, the Lock Screen and the wrist.
    @ObservationIgnored var changed: (Running?) -> Void = { _ in }

    init() {
        let kept = UserDefaults.standard.integer(forKey: "rest-length")
        length = Self.choices.contains(kept) ? kept : 90
        running = Shelf.read("rest")
        if let running, Date.now.timeIntervalSince(running.started) > Double(Self.longest) { self.running = nil }
    }

    /// Ten minutes past the end, you're not resting any more.
    func idle(now: Date = .now) -> Bool { running.map { now.timeIntervalSince($0.ends) > 600 } ?? true }

    func start(after exercise: String, now: Date = .now) {
        kept = nil
        set(Running(started: now, ends: now.addingTimeInterval(Double(length)), exercise: exercise))
    }

    func add(_ seconds: Double, now: Date = .now) {
        guard var timer = running else { return }
        timer.ends = max(timer.ends, now).addingTimeInterval(seconds)
        set(timer)
    }

    func stop() { next() }

    /// Hides the timer, and keeps how long the rest was for the set you're about to do.
    func next(now: Date = .now) {
        if let seconds = rested(now: now) { kept = (seconds, now) }
        set(nil)
    }

    /// Seconds since the last set, to log with the next one.
    func rested(now: Date = .now) -> Int? {
        guard let running else {
            guard let kept, now.timeIntervalSince(kept.at) < 600 else { return nil }
            return kept.seconds
        }
        let seconds = Int(now.timeIntervalSince(running.started))
        return (1...Self.longest).contains(seconds) ? seconds : nil
    }

    /// Catches up after the Lock Screen's buttons changed it.
    func reload() { running = Shelf.read("rest") }

    private func set(_ timer: Running?) {
        running = timer
        Shelf.write("rest", timer)
        changed(timer)
    }
}
