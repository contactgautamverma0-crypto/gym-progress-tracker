import SwiftUI

/// The end of a workout: how it went, saved to Apple Health if you've turned that on.
struct FinishView: View {
    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
    @Environment(Route.self) private var route
    @Environment(\.dismiss) private var dismiss
    @AppStorage("health") private var health = false
    @State private var times: (start: Date, end: Date)?
    @State private var heart: (average: Int, highest: Int)?
    @State private var saved = ""

    private var sets: Int { gym.home?.today.reduce(0) { $0 + $1.sets.filter { !$0.drop }.count } ?? 0 }

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Image(systemName: "checkmark.seal.fill").font(.system(size: 46)).foregroundStyle(Theme.lime).accessibilityHidden(true)
            Text("Workout done").font(.spot(34, .black, relativeTo: .largeTitle)).tracking(-0.8).foregroundStyle(Theme.text)
            Card {
                VStack(spacing: 16) {
                    HStack {
                        Stat(value: "\(sets)", label: sets == 1 ? "set" : "sets")
                        let exercises = gym.home?.today.count ?? 0
                        Stat(value: "\(exercises)", label: exercises == 1 ? "exercise" : "exercises")
                        if let minutes { Stat(value: "\(minutes)", label: minutes == 1 ? "minute" : "minutes") }
                    }
                    if let heart {
                        HStack {
                            Stat(value: "\(heart.average)", label: "average heart rate")
                            Stat(value: "\(heart.highest)", label: "highest")
                        }
                    }
                }
            }
            if !saved.isEmpty { Label(saved, systemImage: "heart.fill").font(.spot(16)).foregroundStyle(Theme.quiet) }
            Spacer(minLength: 0)
            Button("Make a workout photo") {
                dismiss()
                route.open(PhotoStart(which: Day.text()))
            }
            .buttonStyle(BigButton(quiet: true))
            Button("Done") { dismiss() }.buttonStyle(BigButton())
        }
        .padding(22).padding(.top, 14)
        .screen()
        .presentationDetents([.large])
        .presentationBackground(Theme.background)
        .task { await finish() }
    }

    private var minutes: Int? {
        guard let times else { return nil }
        let count = Int(times.end.timeIntervalSince(times.start) / 60)
        return (1...360).contains(count) ? count : nil
    }

    private func finish() async {
        guard times == nil else { return }
        rest.stop()
        let start = gym.started
        gym.finishWorkout()
        guard let start else { return }
        times = (start, .now)
        guard health, let minutes, let times else { return }
        do {
            saved = try await Health.save(from: times.start, to: times.end) ? "\(minutes) min saved to Apple Health" : "Already in Apple Health"
        } catch {
            saved = "Apple Health didn't save it"
        }
        heart = await Health.heartRate(from: times.start, to: times.end)
    }
}
