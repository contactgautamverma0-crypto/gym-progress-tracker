import Foundation
import HealthKit

/// Apple Health. What's read stays on the phone, unless you choose to use your weight in your account.
enum Health {
    static let store = HKHealthStore()
    static var available: Bool { HKHealthStore.isHealthDataAvailable() }

    private static let heartRate = HKQuantityType(.heartRate)
    private static let bodyMass = HKQuantityType(.bodyMass)
    private static let energy = HKQuantityType(.activeEnergyBurned)
    static let beats = HKUnit.count().unitDivided(by: .minute())

    static func ask() async throws {
        try await store.requestAuthorization(
            toShare: [HKWorkoutType.workoutType(), energy],
            read: [HKWorkoutType.workoutType(), heartRate, bodyMass, energy])
    }

    /// Whether workouts can be saved. Apple never says whether reading is allowed.
    static var canSave: Bool { available && store.authorizationStatus(for: .workoutType()) == .sharingAuthorized }

    static var configuration: HKWorkoutConfiguration {
        let configuration = HKWorkoutConfiguration()
        configuration.activityType = .traditionalStrengthTraining
        configuration.locationType = .indoor
        return configuration
    }

    /// Saves a strength workout, unless the watch or another app already has one for then. Returns whether it saved.
    static func save(from start: Date, to end: Date) async throws -> Bool {
        guard canSave, end > start else { return false }
        let during = HKQuery.predicateForSamples(withStart: start, end: end)
        let strength = HKQuery.predicateForWorkouts(with: .traditionalStrengthTraining)
        let both = NSCompoundPredicate(andPredicateWithSubpredicates: [during, strength])
        let already = try await HKSampleQueryDescriptor(
            predicates: [.workout(both)], sortDescriptors: [], limit: 1
        ).result(for: store)
        guard already.isEmpty else { return false }
        let builder = HKWorkoutBuilder(healthStore: store, configuration: configuration, device: .local())
        try await builder.beginCollection(at: start)
        try await builder.endCollection(at: end)
        _ = try await builder.finishWorkout()
        return true
    }

    static func latestWeight() async -> Double? {
        let found = try? await HKSampleQueryDescriptor(
            predicates: [.quantitySample(type: bodyMass)],
            sortDescriptors: [SortDescriptor(\.endDate, order: .reverse)], limit: 1
        ).result(for: store)
        guard let kg = found?.first?.quantity.doubleValue(for: .gramUnit(with: .kilo)) else { return nil }
        return (kg * 10).rounded() / 10
    }

    /// Average and highest heart rate, if a watch was recording it.
    static func heartRate(from start: Date, to end: Date) async -> (average: Int, highest: Int)? {
        let during = HKQuery.predicateForSamples(withStart: start, end: end)
        let found = try? await HKStatisticsQueryDescriptor(
            predicate: .quantitySample(type: heartRate, predicate: during), options: [.discreteAverage, .discreteMax]
        ).result(for: store)
        guard let average = found??.averageQuantity(), let highest = found??.maximumQuantity() else { return nil }
        return (Int(average.doubleValue(for: beats).rounded()), Int(highest.doubleValue(for: beats).rounded()))
    }
}
