import SwiftUI
import WatchKit

@main
struct SpotWatchApp: App {
    @State private var gym: Gym
    @State private var rest: Rest
    @State private var session: WorkoutSession
    @Environment(\.scenePhase) private var phase

    init() {
        let gym = Gym(), rest = Rest(), session = WorkoutSession()
        _gym = State(initialValue: gym)
        _rest = State(initialValue: rest)
        _session = State(initialValue: session)
        #if DEBUG
        if ProcessInfo.processInfo.environment["SPOT_PAGE"] == "rest" { rest.start(after: "Bench press") } else { rest.stop() }
        #endif
        rest.changed = { WristTap.follow($0) }
        PhoneLink.shared.start { key in
            if let key { gym.signIn(key); Task { await gym.refresh() } } else { Task { await gym.signOut() } }
        }
    }

    /// Opens straight on one screen, for the pictures GitHub takes.
    private static var testPage: Exercise? {
        #if DEBUG
        guard ProcessInfo.processInfo.environment["SPOT_PAGE"] != nil else { return nil }
        return Exercise(name: "Bench press", equipment: "barbell", group: "", words: "", weight: 82.5, reps: 8, yours: true)
        #else
        return nil
        #endif
    }

    var body: some Scene {
        WindowGroup {
            Group {
                if let page = Self.testPage {
                    NavigationStack { WatchLog(exercise: page) }
                } else if gym.signedIn { WatchHome() } else { WatchSignIn() }
            }
            .environment(gym).environment(rest).environment(session)
            .tint(Theme.lime)
        }
        .onChange(of: phase) { _, now in
            if now == .active { Task { await gym.refresh() } }
        }
    }
}

struct WatchSignIn: View {
    var body: some View {
        VStack(spacing: 10) {
            Image("Mark").resizable().scaledToFit().frame(width: 54).accessibilityHidden(true)
            Text("Open Spot Me Bro on your iPhone").font(.spot(17, .bold)).multilineTextAlignment(.center)
            Text("Sign in there and the watch follows.").font(.spot(14)).foregroundStyle(Theme.quiet).multilineTextAlignment(.center)
        }
        .padding()
    }
}

struct WatchHome: View {
    @Environment(Gym.self) private var gym
    @Environment(WorkoutSession.self) private var session

    private var list: [Exercise] {
        guard let home = gym.home else { return [] }
        let planned = home.plan?.exercises.map(\.asExercise) ?? []
        let names = Set(planned.map { $0.name.lowercased() })
        return planned + gym.exercises.filter { $0.yours && !names.contains($0.name.lowercased()) }.prefix(planned.isEmpty ? 20 : 6)
    }

    var body: some View {
        NavigationStack {
            List {
                Section {
                    if session.running {
                        HStack {
                            Label(session.heartRate.map { "\($0)" } ?? "--", systemImage: "heart.fill").foregroundStyle(.red)
                                .accessibilityLabel(session.heartRate.map { "Heart rate \($0)" } ?? "Heart rate starting")
                            Spacer()
                            if let started = session.started { Text(started, style: .timer).monospacedDigit().multilineTextAlignment(.trailing) }
                        }
                        .font(.spot(17, .bold))
                        Button("End workout", role: .destructive) { Task { await session.end(); gym.finishWorkout() } }
                    } else {
                        Button { Task { await session.start() } } label: {
                            Label("Start workout", systemImage: "play.fill").font(.spot(17, .bold)).foregroundStyle(Theme.onLime)
                        }
                        .listRowBackground(RoundedRectangle(cornerRadius: 14).fill(Theme.lime))
                        .accessibilityHint("Records your heart rate and saves to Apple Health")
                    }
                    if let problem = session.problem { Text(problem).font(.spot(13)).foregroundStyle(Theme.flame) }
                }
                Section(gym.home?.plan?.title ?? "Your exercises") {
                    ForEach(list) { item in
                        NavigationLink(value: item) {
                            HStack {
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(item.name).font(.spot(16, .bold))
                                    if let weight = item.weight, let reps = item.reps {
                                        Text(setText(weight, reps)).font(.spot(14)).foregroundStyle(Theme.quiet)
                                    }
                                }
                                Spacer(minLength: 2)
                                let done = count(item.name)
                                if done > 0 { Text("\(done)").font(.spot(15, .bold)).foregroundStyle(Theme.lime).accessibilityLabel(plural(done, "set") + " done") }
                            }
                        }
                    }
                    if list.isEmpty { Text(gym.loading ? "Loading" : "Log your first set on your iPhone.").foregroundStyle(Theme.quiet) }
                }
            }
            .navigationTitle("Today")
            .navigationDestination(for: Exercise.self) { WatchLog(exercise: $0) }
            .task {
                await gym.refresh()
                await gym.loadExercises()
            }
        }
    }

    private func count(_ name: String) -> Int {
        gym.home?.today.first { $0.name.caseInsensitiveCompare(name) == .orderedSame }?.sets.filter { !$0.drop }.count ?? 0
    }
}

private extension PlannedExercise {
    var asExercise: Exercise {
        Exercise(name: name, equipment: equipment, group: "", picture: picture, words: "", weight: weight, reps: reps, last: last, yours: true)
    }
}

/// One exercise: turn the crown for the weight or reps, tap to log, then rest.
struct WatchLog: View {
    enum Part: Hashable { case weight, reps }

    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
    let exercise: Exercise
    @State private var weight: Double
    @State private var reps: Double
    @FocusState private var part: Part?

    init(exercise: Exercise) {
        self.exercise = exercise
        _weight = State(initialValue: exercise.weight ?? 20)
        _reps = State(initialValue: Double(exercise.reps ?? 8))
    }

    var body: some View {
        VStack(spacing: 8) {
            if let timer = rest.running {
                WatchRest(timer: timer)
            } else {
                HStack(spacing: 6) {
                    box(weight.plain, "kg", .weight)
                        .digitalCrownRotation($weight, from: 0.5, through: 500, by: 0.5, sensitivity: .medium, isHapticFeedbackEnabled: true)
                    box("\(Int(reps))", "reps", .reps)
                        .digitalCrownRotation($reps, from: 1, through: 100, by: 1, sensitivity: .low, isHapticFeedbackEnabled: true)
                }
                Button(action: log) { Text("Log set").font(.spot(18, .bold)).foregroundStyle(Theme.onLime).frame(maxWidth: .infinity) }
                    .buttonStyle(.borderedProminent)
                    .accessibilityIdentifier("log-set")
            }
            if let banner = gym.banner {
                Text(banner.words).font(.spot(13, .bold)).foregroundStyle(banner.kind == .problem ? Theme.flame : Theme.lime)
                    .multilineTextAlignment(.center).lineLimit(2).minimumScaleFactor(0.8)
            }
        }
        .navigationTitle(exercise.name)
        .navigationBarTitleDisplayMode(.inline)
        .onAppear { part = .weight }
    }

    private func box(_ value: String, _ unit: String, _ mine: Part) -> some View {
        VStack(spacing: 0) {
            Text(value).font(.spot(32, .black)).monospacedDigit().minimumScaleFactor(0.6).lineLimit(1)
            Text(unit).font(.spot(13, .bold)).foregroundStyle(Theme.quiet)
        }
        .frame(maxWidth: .infinity, minHeight: 72)
        .background(Theme.raised, in: .rect(cornerRadius: 16))
        .overlay { RoundedRectangle(cornerRadius: 16).stroke(part == mine ? Theme.lime : .clear, lineWidth: 2.5) }
        .focusable().focused($part, equals: mine)
        .onTapGesture { part = mine }
        .accessibilityElement(children: .combine)
        .accessibilityAdjustableAction { direction in
            let up = direction == .increment
            if mine == .weight { weight = max(0.5, weight + (up ? 2.5 : -2.5)) } else { reps = max(1, reps + (up ? 1 : -1)) }
        }
    }

    private func log() {
        let item = SetToSend(
            exercise: exercise.name, day: Day.text(), weight: (weight * 2).rounded() / 2, reps: Int(reps), rest: rest.rested(), equipment: exercise.equipment)
        WKInterfaceDevice.current().play(.success)
        rest.start(after: exercise.name)
        Task { await gym.log(item) }
    }
}

struct WatchRest: View {
    @Environment(Rest.self) private var rest
    var timer: Rest.Running

    var body: some View {
        TimelineView(.periodic(from: .now, by: 1)) { time in
            let left = timer.ends.timeIntervalSince(time.date), whole = timer.ends.timeIntervalSince(timer.started)
            VStack(spacing: 8) {
                ZStack {
                    Circle().stroke(Theme.raised, lineWidth: 8)
                    Circle().trim(from: 0, to: max(0, left / max(1, whole))).stroke(Theme.lime, style: .init(lineWidth: 8, lineCap: .round)).rotationEffect(.degrees(-90))
                    VStack(spacing: -2) {
                        Text(left > 0 ? words(left) : "Go").font(.spot(32, .black)).monospacedDigit()
                        Text("rest").font(.spot(13, .bold)).foregroundStyle(Theme.quiet)
                    }
                }
                .frame(maxHeight: 108)
                HStack(spacing: 6) {
                    Button("+30") { rest.add(30) }.accessibilityLabel("Rest 30 seconds longer")
                    Button("Next set") { rest.next() }.tint(Theme.lime)
                }
                .font(.spot(15, .bold))
            }
        }
    }

    private func words(_ seconds: TimeInterval) -> String {
        let whole = Int(seconds.rounded(.up))
        return String(format: "%d:%02d", whole / 60, whole % 60)
    }
}
