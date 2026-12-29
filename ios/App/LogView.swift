import SwiftUI

/// Logging one exercise, a set at a time.
struct LogView: View {
    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
    @Environment(\.dismiss) private var dismiss
    let exercise: Exercise
    /// The day it was, for a workout you forgot to log.
    @State private var date = Date.now
    /// What's logged on that day, when it isn't today.
    @State private var older: [LoggedSet] = []
    @State private var weight: Double
    @State private var reps: Int
    @State private var drops: [Lifted] = []
    /// How many the same to log at once.
    @State private var count = 1
    @State private var logged = 0

    init(exercise: Exercise) {
        self.exercise = exercise
        _weight = State(initialValue: exercise.weight ?? 20)
        _reps = State(initialValue: exercise.reps ?? 8)
    }

    private var day: String { Day.text(date) }
    private var isToday: Bool { day == Day.text() }

    private var sets: [LoggedSet] {
        guard isToday else { return older }
        return gym.home?.today.first { $0.name.caseInsensitiveCompare(exercise.name) == .orderedSame }?.sets ?? []
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    HStack(spacing: 15) {
                        LiftPicture(path: exercise.picture, size: 84)
                        VStack(alignment: .leading, spacing: 4) {
                            Text(exercise.name).font(.spot(25, .black, relativeTo: .title2)).tracking(-0.5).foregroundStyle(Theme.text)
                            Text(exercise.last.map { "Last time: \(setText($0.weight, $0.reps))" } ?? "Your first time logging this")
                                .font(.spot(16)).foregroundStyle(Theme.quiet)
                        }
                        Spacer(minLength: 0)
                    }
                    if exercise.picture != nil {
                        NavigationLink { GuideView(name: exercise.name, logging: true) } label: {
                            Label("How to do it", systemImage: "book").font(.spot(16, .bold)).foregroundStyle(Theme.lime)
                                .frame(maxWidth: .infinity, minHeight: 44, alignment: .leading).contentShape(.rect)
                        }
                        .buttonStyle(.plain).accessibilityIdentifier("guide")
                    }
                    Card {
                        VStack(spacing: 16) {
                            WeightDial(title: exercise.equipment == "dumbbell" ? "Each" : "Weight", weight: $weight)
                            if exercise.equipment == "barbell", let plates = Plates(weight), !plates.side.isEmpty {
                                VStack(spacing: 5) {
                                    Barbell(plates: plates)
                                    Text(plates.words).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                                }
                            }
                            Divider().overlay(Theme.line.opacity(0.5))
                            RepsDial(title: "Reps", reps: $reps)
                            ForEach(drops.indices, id: \.self) { at in
                                Divider().overlay(Theme.line.opacity(0.5))
                                WeightDial(title: "Drop \(at + 1)", weight: $drops[at].weight)
                                RepsDial(title: "Reps", reps: $drops[at].reps)
                            }
                        }
                    }
                    HStack(spacing: 2) {
                        if drops.count < 4 {
                            Button { addDrop() } label: { Label("Add a drop", systemImage: "arrow.down.right").font(.spot(16, .bold)).lineLimit(1).frame(minHeight: 44) }
                        }
                        if !drops.isEmpty {
                            Button { drops.removeLast() } label: { IconLabel(icon: "xmark.circle", size: 18) }.foregroundStyle(Theme.quiet).accessibilityLabel("Remove the last drop")
                        }
                        Spacer(minLength: 0)
                        few("minus", "Fewer sets", -1, on: count > 1)
                        Text(plural(count, "set")).font(.spot(17, .black)).foregroundStyle(Theme.text).monospacedDigit().lineLimit(1).frame(minWidth: 58)
                        few("plus", "More sets", 1, on: count < 10)
                    }
                    .buttonStyle(.plain).foregroundStyle(Theme.lime).padding(.leading, 4)
                    Button(action: log) { Text(count > 1 ? "Log \(count) sets" : sets.isEmpty ? "Log set" : "Log another set") }
                        .buttonStyle(BigButton())
                        .disabled(!sensible)
                        .accessibilityIdentifier("log-set")
                    if !sensible, !drops.isEmpty {
                        Text("Each drop has to be lighter than the weight before it.").font(.spot(15)).foregroundStyle(Theme.flame)
                    }
                    if isToday, rest.idle() {
                        Button { rest.start(after: exercise.name) } label: {
                            Label("Start rest timer", systemImage: "timer").font(.spot(16, .bold)).foregroundStyle(Theme.lime)
                                .frame(maxWidth: .infinity, minHeight: 44).contentShape(.rect)
                        }
                        .buttonStyle(.plain)
                    }
                    if !sets.isEmpty { logs }
                    Card(padding: 12) {
                        DatePicker("Date", selection: $date, in: ...Date.now, displayedComponents: .date).font(.spot(17, .bold)).foregroundStyle(Theme.quiet).tint(Theme.lime)
                    }
                }
                .padding(16).column()
            }
            .scrollDismissesKeyboard(.interactively)
            .task(id: "\(day) \(gym.edits)") { await look() }
            .screen()
            .restBar()
            .overlay(alignment: .top) { BannerView() }
            .toolbar { ToolbarItem(placement: .topBarTrailing) { Button("Done") { dismiss() }.font(.spot(17, .bold)) } }
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationBackground(Theme.background)
        .sensoryFeedback(.impact, trigger: logged)
    }

    private var logs: some View {
        Card {
            VStack(alignment: .leading, spacing: 4) {
                Text(Day.words(day)).font(.spot(17, .black)).foregroundStyle(Theme.text).accessibilityAddTraits(.isHeader)
                ForEach(sets) { item in
                    HStack {
                        Text((item.drop ? "Drop: " : "") + setText(item.weight, item.reps)).font(.spot(17)).monospacedDigit()
                            .foregroundStyle(item.drop ? Theme.quiet : Theme.text)
                        Spacer()
                        if item.id > 0 {
                            Button { Task { await gym.delete(item) } } label: { IconLabel(icon: "trash") }
                                .foregroundStyle(Theme.quiet).accessibilityLabel("Delete \(setText(item.weight, item.reps))")
                        } else {
                            Image(systemName: "arrow.up.circle").foregroundStyle(Theme.quiet).frame(width: 44, height: 44).accessibilityLabel("Waiting to send")
                        }
                    }
                }
            }
        }
    }

    private func few(_ icon: String, _ name: String, _ by: Int, on: Bool) -> some View {
        Button { count += by } label: {
            Image(systemName: icon).font(.system(size: 15, weight: .bold)).foregroundStyle(Theme.text).frame(width: 40, height: 40).background(Theme.card, in: .circle).frame(width: 44, height: 44)
        }
        .disabled(!on).opacity(on ? 1 : 0.35).accessibilityLabel(name)
    }

    private var sensible: Bool {
        var before = weight
        guard weight > 0 else { return false }
        for drop in drops {
            guard drop.weight > 0, drop.weight < before else { return false }
            before = drop.weight
        }
        return true
    }

    private func addDrop() {
        let before = drops.last?.weight ?? weight
        drops.append(Lifted(weight: max(0.5, (before * 0.8 / 2.5).rounded() * 2.5), reps: reps))
    }

    private func log() {
        let item = SetToSend(
            exercise: exercise.name, day: day, weight: weight, reps: reps, rest: isToday ? rest.rested() : nil, equipment: exercise.equipment, drops: drops,
            sets: count > 1 ? count : nil)
        logged += 1
        if isToday { rest.start(after: exercise.name) }
        (drops, count) = ([], 1)
        Task { await gym.log(item) }
    }

    /// What's already logged on an older day.
    private func look() async {
        guard !isToday else { return }
        let asked = day
        let found = try? await gym.api.workout(asked)
        guard asked == day else { return }
        older = found?.exercises.first { $0.name.caseInsensitiveCompare(exercise.name) == .orderedSame }?.sets ?? []
    }
}

struct WeightDial: View {
    var title: String
    @Binding var weight: Double
    @State private var typing = ""
    @FocusState private var focused: Bool

    var body: some View {
        HStack(spacing: 6) {
            Text(title).font(.spot(17, .bold)).foregroundStyle(Theme.quiet).lineLimit(1).minimumScaleFactor(0.7)
            Spacer(minLength: 0)
            step("minus", -2.5)
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                TextField("0", text: $typing)
                    .keyboardType(.decimalPad).focused($focused).multilineTextAlignment(.trailing)
                    .font(.spot(32, .black, relativeTo: .title)).foregroundStyle(Theme.text).frame(width: 88)
                    .accessibilityLabel("\(title) in kilograms")
                Text("kg").font(.spot(16, .bold)).foregroundStyle(Theme.quiet).fixedSize()
            }
            .frame(width: 118)
            step("plus", 2.5)
        }
        .onAppear { typing = weight.plain }
        .onChange(of: weight) { _, now in if !focused { typing = now.plain } }
        .onChange(of: typing) { _, now in
            guard focused else { return }
            weight = min(1000, (Double(now.replacingOccurrences(of: ",", with: ".")) ?? 0))
        }
        .onChange(of: focused) { _, now in if !now { typing = weight.plain } }
        .toolbar { KeyboardDone(focused: focused) { focused = false } }
    }

    private func step(_ icon: String, _ by: Double) -> some View {
        Button {
            focused = false
            // To the next 2.5 kg, so 81 goes to 82.5 and not 83.5.
            let steps = weight / 2.5
            let next = by > 0 ? (steps + 0.001).rounded(.down) + 1 : (steps - 0.001).rounded(.up) - 1
            weight = min(1000, max(0.5, next * 2.5))
        } label: { DialKey(icon: icon) }
        .buttonRepeatBehavior(.enabled).buttonStyle(.plain)
        .accessibilityLabel(by > 0 ? "More \(title.lowercased())" : "Less \(title.lowercased())")
    }
}

struct RepsDial: View {
    var title: String
    @Binding var reps: Int

    var body: some View {
        HStack(spacing: 6) {
            Text(title).font(.spot(17, .bold)).foregroundStyle(Theme.quiet)
            Spacer(minLength: 0)
            Button { reps = max(1, reps - 1) } label: { DialKey(icon: "minus") }.accessibilityLabel("Fewer reps")
            Text("\(reps)").font(.spot(32, .black, relativeTo: .title)).foregroundStyle(Theme.text).monospacedDigit()
                .contentTransition(.numericText()).frame(width: 118).accessibilityLabel("\(reps) reps")
            Button { reps = min(100, reps + 1) } label: { DialKey(icon: "plus") }.accessibilityLabel("More reps")
        }
        .buttonStyle(.plain).buttonRepeatBehavior(.enabled)
    }
}

struct DialKey: View {
    var icon: String
    var body: some View {
        Image(systemName: icon).font(.system(size: 18, weight: .bold)).foregroundStyle(Theme.text)
            .frame(width: 50, height: 50).background(Theme.raised, in: .circle)
    }
}
