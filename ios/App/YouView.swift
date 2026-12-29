import SwiftUI

struct YouView: View {
    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
    @AppStorage("health") private var health = false
    @State private var weighed: Double?
    @State private var leaving = false
    @State private var problem: String?

    var body: some View {
        @Bindable var rest = rest
        NavigationStack {
            List {
                if let home = gym.home {
                    Section {
                        VStack(spacing: 18) {
                            HStack(spacing: 14) {
                                Text(home.user.username.prefix(1).uppercased())
                                    .font(.spot(28, .black)).foregroundStyle(Theme.onLime)
                                    .frame(width: 62, height: 62).background(Theme.lime, in: .circle).accessibilityHidden(true)
                                Text(home.user.username).font(.spot(26, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
                                Spacer(minLength: 0)
                            }
                            HStack {
                                Stat(value: "\(home.workoutCount)", label: "workouts")
                                Stat(value: "\(home.streak.best)", label: "best streak")
                                Stat(value: "\(home.badges.earned)", label: "badges")
                            }
                        }
                        .padding(.vertical, 6)
                    }
                    .listRowBackground(Theme.card)
                }
                if Health.available { healthSection }
                Section("Rest timer") {
                    Picker("Rest between sets", selection: $rest.length) {
                        ForEach(Rest.choices, id: \.self) { Text(clock(Double($0))).tag($0) }
                    }
                }
                .listRowBackground(Theme.card)
                Section("Training") {
                    NavigationLink { PlanView() } label: { Label("Weekly plan", systemImage: "calendar").foregroundStyle(Theme.text) }
                    NavigationLink { CardioView() } label: { Label("Cardio", systemImage: "figure.run").foregroundStyle(Theme.text) }
                }
                .listRowBackground(Theme.card)
                Section("On the website") {
                    website("Food log and scanner", "fork.knife", "food")
                    website("Workout photos", "camera", "photo")
                    website("Friends, stories and posts", "person.2", "sharing")
                    website("Badges", "medal", "badges")
                }
                .listRowBackground(Theme.card)
                Section {
                    website("Privacy", "hand.raised", "privacy")
                    website("Terms", "doc.text", "terms")
                    website("Credits", "heart", "credits")
                    Button("Sign out", role: .destructive) { leaving = true }
                } footer: {
                    Text("Exercise pictures: [Exercise data by RepDB (repdb.co)](https://repdb.co)\nVersion \(version)").font(.spot(13, relativeTo: .footnote))
                }
                .listRowBackground(Theme.card)
            }
            .font(.spot(17))
            .scrollContentBackground(.hidden)
            .screen()
            .navigationTitle("You")
            .task { if health { weighed = await Health.latestWeight() } }
            .confirmationDialog("Sign out?", isPresented: $leaving, titleVisibility: .visible) {
                Button("Sign out", role: .destructive) { Task { await gym.signOut() } }
            } message: {
                Text(gym.outbox.isEmpty
                    ? "Your workouts stay in your account."
                    : "\(plural(gym.outbox.count, "set")) still to send will be lost. Go online first to keep them.")
            }
        }
    }

    private var version: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "" }

    private func website(_ name: String, _ icon: String, _ path: String) -> some View {
        Link(destination: gym.server.appendingPathComponent(path)) {
            HStack {
                Label(name, systemImage: icon).foregroundStyle(Theme.text)
                Spacer()
                Image(systemName: "arrow.up.right").font(.footnote.bold()).foregroundStyle(Theme.quiet)
            }
        }
    }

    private var healthSection: some View {
        Section {
            Toggle("Save workouts to Apple Health", isOn: Binding(get: { health }, set: turn)).tint(Theme.lime)
            if health, let weighed, weighed != gym.home?.user.bodyweight {
                Button("Use my weight from Health: \(weighed.plain) kg") { Task { await gym.use(bodyweight: weighed) } }
            }
            if let problem { Text(problem).foregroundStyle(Theme.flame) }
        } header: {
            Text("Apple Health")
        } footer: {
            Text("Heart rate and everything else from Health stays on this phone. Your weight is only sent to your account if you tap to use it.")
                .font(.spot(13, relativeTo: .footnote))
        }
        .listRowBackground(Theme.card)
    }

    private func turn(_ on: Bool) {
        problem = nil
        guard on else { health = false; return }
        Task {
            do {
                try await Health.ask()
                health = Health.canSave
                if health { weighed = await Health.latestWeight() } else { problem = "Turn on Workouts for Spot Me Bro in the Health app, under Sharing, then Apps." }
            } catch {
                problem = "Apple Health didn't open. Try again."
            }
        }
    }
}

/// The end of a workout: how it went, saved to Apple Health if you've turned that on.
struct FinishView: View {
    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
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
            Link(destination: gym.server.appendingPathComponent("photo")) { Text("Make a workout photo") }.buttonStyle(BigButton(quiet: true))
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
