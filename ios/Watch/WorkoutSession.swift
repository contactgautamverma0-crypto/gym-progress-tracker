import Foundation
import HealthKit
import Observation

/// A strength workout on the watch, with live heart rate. Apple Health gets it at the end.
@MainActor @Observable
final class WorkoutSession: NSObject {
    private(set) var running = false
    private(set) var started: Date?
    private(set) var heartRate: Int?
    private(set) var problem: String?
    @ObservationIgnored private var session: HKWorkoutSession?
    @ObservationIgnored private var builder: HKLiveWorkoutBuilder?

    func start() async {
        guard !running else { return }
        problem = nil
        do {
            try await Health.ask()
            let session = try HKWorkoutSession(healthStore: Health.store, configuration: Health.configuration)
            let builder = session.associatedWorkoutBuilder()
            builder.dataSource = HKLiveWorkoutDataSource(healthStore: Health.store, workoutConfiguration: Health.configuration)
            builder.delegate = self
            let now = Date.now
            session.startActivity(with: now)
            try await builder.beginCollection(at: now)
            (self.session, self.builder, started, running) = (session, builder, now, true)
        } catch {
            problem = "Couldn't start. Allow Spot Me Bro in the watch's Settings, under Health."
        }
    }

    func end() async {
        guard let session, let builder else { return }
        let now = Date.now
        session.end()
        do {
            try await builder.endCollection(at: now)
            _ = try await builder.finishWorkout()
        } catch {
            problem = "Apple Health didn't save that workout."
        }
        (self.session, self.builder, started, heartRate, running) = (nil, nil, nil, nil, false)
    }
}

extension WorkoutSession: HKLiveWorkoutBuilderDelegate {
    nonisolated func workoutBuilder(_ builder: HKLiveWorkoutBuilder, didCollectDataOf types: Set<HKSampleType>) {
        let kind = HKQuantityType(.heartRate)
        guard types.contains(kind), let latest = builder.statistics(for: kind)?.mostRecentQuantity() else { return }
        let beats = Int(latest.doubleValue(for: Health.beats).rounded())
        Task { @MainActor in heartRate = beats }
    }

    nonisolated func workoutBuilderDidCollectEvent(_ builder: HKLiveWorkoutBuilder) {}
}
