import Charts
import SwiftUI

struct LiftsView: View {
    @Environment(Gym.self) private var gym
    @State private var group: String?

    private var groups: [String] {
        var seen = Set<String>()
        return (gym.lifts ?? []).map(\.group).filter { seen.insert($0).inserted }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 10) {
                    if let lifts = gym.lifts {
                        if lifts.isEmpty {
                            ContentUnavailableView("Nothing to chart yet", systemImage: "chart.line.uptrend.xyaxis", description: Text("Log a set and your progress shows up here."))
                                .padding(.top, 60)
                        } else {
                            NavigationLink { AveragesView() } label: { RowLabel(name: "What people like you lift", icon: "chart.bar.fill") }
                                .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20))
                        }
                        if groups.count > 1 {
                            ScrollView(.horizontal) {
                                HStack(spacing: 8) {
                                    Chip(name: "All \(lifts.count)", on: group == nil) { group = nil }
                                    ForEach(groups, id: \.self) { name in Chip(name: name, on: group == name) { group = name } }
                                }
                            }
                            .scrollIndicators(.hidden).scrollClipDisabled()
                        }
                        ForEach(lifts.filter { group == nil || $0.group == group }) { lift in
                            NavigationLink { LiftView(id: lift.id, name: lift.name) } label: { row(lift) }.buttonStyle(.plain)
                        }
                    } else {
                        ProgressView().padding(.top, 120)
                    }
                }
                .padding(.horizontal, 16).padding(.bottom, 24).column()
            }
            .refreshable { await gym.loadLifts() }
            .screen()
            .navigationTitle("Progress")
            .task(id: gym.edits) { await gym.loadLifts() }
        }
    }

    private func latest(_ lift: Lift) -> String {
        guard let last = lift.points.last else { return "" }
        return last.record ? "New record, \(Day.inWords(last.day))" : Day.words(last.day)
    }

    private func row(_ lift: Lift) -> some View {
        Card(padding: 13) {
            HStack(spacing: 13) {
                LiftPicture(path: lift.picture)
                VStack(alignment: .leading, spacing: 2) {
                    Text(lift.name).font(.spot(17, .bold)).foregroundStyle(Theme.text).multilineTextAlignment(.leading)
                    Text("Est. max \(lift.best.plain) kg").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                    Text(latest(lift))
                        .font(.spot(14, relativeTo: .footnote)).foregroundStyle(lift.points.last?.record == true ? Theme.lime : Theme.quiet)
                }
                Spacer(minLength: 6)
                if lift.points.count > 1 {
                    Chart(lift.points) {
                        LineMark(x: .value("Day", $0.date), y: .value("Max", $0.max)).foregroundStyle(Theme.lime).lineStyle(.init(lineWidth: 2.5, lineCap: .round))
                    }
                    .chartXAxis(.hidden).chartYAxis(.hidden).chartYScale(domain: .automatic(includesZero: false))
                    .frame(width: 74, height: 34).accessibilityHidden(true)
                }
            }
        }
        .contentShape(.rect)
    }
}

/// One lift: where it stands, what to do next, its chart, and every workout.
struct LiftView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.log) private var log
    @Environment(\.dismiss) private var dismiss
    var id: Int
    var name: String
    @State private var lift: LiftDetail?
    @State private var problem: String?
    @State private var all = false
    @State private var editing: WorkoutDetail?
    @State private var deleting: (day: String, item: LiftDetail.Session.Item)?

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 12) {
                if let lift {
                    head(lift)
                    stats(lift)
                    if let usual = lift.usual {
                        Card {
                            VStack(alignment: .leading, spacing: 10) {
                                UsualLift(row: usual)
                                NavigationLink { AveragesView() } label: { Text("More about these").font(.spot(15, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 34).contentShape(.rect) }.buttonStyle(.plain)
                            }
                        }
                    }
                    next(lift)
                    LiftChart(sessions: lift.workouts.reversed())
                    if lift.hasGuide {
                        NavigationLink { GuideView(name: lift.name) } label: { RowLabel(name: "How to do it", icon: "book.fill") }
                            .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20)).accessibilityIdentifier("guide")
                    }
                    SectionTitle(words: "History").padding(.top, 14)
                    ForEach(all ? lift.workouts : Array(lift.workouts.prefix(5))) { session in history(session) }
                    if !all, lift.workouts.count > 5 {
                        Button("Show \(plural(lift.workouts.count - 5, "older workout"))") { all = true }.buttonStyle(BigButton(quiet: true))
                    }
                    equipment(lift)
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle(name)
        .navigationBarTitleDisplayMode(.inline)
        .task(id: gym.edits) { await load() }
        .sheet(item: $editing) { WorkoutEditor(workout: $0) { _ in } }
        .confirmationDialog("Delete this set?", isPresented: Binding { deleting != nil } set: { if !$0 { deleting = nil } }, titleVisibility: .visible, presenting: deleting) { which in
            Button("Delete \(setText(which.item.weight, which.item.reps))", role: .destructive) {
                Task { await gym.delete(LoggedSet(id: which.item.id, weight: which.item.weight, reps: which.item.reps, drop: which.item.drop)) }
            }
        } message: { which in
            Text("\(setText(which.item.weight, which.item.reps)) from \(Day.inWords(which.day)). This can't be undone.")
        }
    }

    private func head(_ lift: LiftDetail) -> some View {
        HStack(spacing: 15) {
            LiftPicture(path: lift.picture, size: 84)
            VStack(alignment: .leading, spacing: 6) {
                Text(lift.name).font(.spot(27, .black, relativeTo: .title)).tracking(-0.6).foregroundStyle(Theme.text)
                Text("\(plural(lift.workouts.count, "workout")) since \(Day.inWords(lift.workouts.last?.day ?? ""))").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                let status = Self.statuses[lift.status] ?? ("Building", "chart.line.uptrend.xyaxis")
                Label(status.0, systemImage: status.1).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(lift.status == "plateau" ? Theme.flame : Theme.lime)
                    .padding(.horizontal, 11).padding(.vertical, 6).background((lift.status == "plateau" ? Theme.flame : Theme.lime).opacity(0.14), in: .capsule)
            }
            Spacer(minLength: 0)
        }
    }

    private static let statuses = [
        "record": ("New record", "trophy.fill"), "plateau": ("Plateau", "pause.fill"),
        "building": ("Building", "chart.line.uptrend.xyaxis"), "baseline": ("First workout", "flag.fill"),
    ]

    private func stats(_ lift: LiftDetail) -> some View {
        Card {
            Grid(alignment: .topLeading, horizontalSpacing: 14, verticalSpacing: 18) {
                GridRow {
                    figure("Best estimated max", lift.best.estimate, "kg", "Reached \(Day.inWords(lift.bestDay))")
                    if let last = lift.workouts.first { figure("Last workout", last.max.estimate, "kg", "Best set \(setText(last.best.weight, last.best.reps))") }
                }
                GridRow {
                    figure("Trend", lift.trend?.value ?? "Not yet", lift.trend?.unit ?? "", lift.trend == nil ? "Needs 3 workouts over 2 weeks" : "Over the last \(min(8, lift.workouts.count)) workouts")
                    let tonnes = lift.volume >= 1000
                    figure("Total lifted", tonnes ? (lift.volume / 1000).estimate : lift.volume.whole, tonnes ? "tonnes" : "kg", plural(lift.sets, "set"))
                }
            }
        }
    }

    private func figure(_ name: String, _ value: String, _ unit: String, _ note: String) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Text(name).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            HStack(alignment: .firstTextBaseline, spacing: 4) {
                Text(value).font(.spot(25, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
                Text(unit).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            }
            .minimumScaleFactor(0.7).lineLimit(1)
            Text(note).font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private func next(_ lift: LiftDetail) -> some View {
        Card(padding: 18) {
            VStack(alignment: .leading, spacing: 8) {
                Text("Next workout").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
                Text(lift.advice.headline).font(.spot(22, .black, relativeTo: .title3)).foregroundStyle(Theme.text)
                Text(lift.advice.detail).font(.spot(17)).foregroundStyle(Theme.quiet)
                if lift.equipment == "barbell", let plates = Plates(lift.advice.weight) {
                    Barbell(plates: plates).padding(.top, 6)
                    Text(plates.words).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).frame(maxWidth: .infinity)
                }
                Button("Log \(setText(lift.advice.weight, lift.advice.reps))") { log(exercise(lift)) }.buttonStyle(BigButton()).padding(.top, 6)
            }
        }
    }

    private func exercise(_ lift: LiftDetail) -> Exercise {
        Exercise(
            name: lift.name, equipment: lift.equipment, group: "", picture: lift.picture, words: "", weight: lift.advice.weight, reps: lift.advice.reps,
            last: lift.workouts.first?.best, yours: true)
    }

    private func history(_ session: LiftDetail.Session) -> some View {
        Card(padding: 0) {
            VStack(alignment: .leading, spacing: 0) {
                HStack(spacing: 9) {
                    Text(Day.words(session.day)).font(.spot(18, .black)).foregroundStyle(Theme.text)
                    if session.record { Label("Record", systemImage: "trophy.fill").font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(Theme.lime) }
                    Spacer(minLength: 0)
                    Button { edit(session.day) } label: { IconLabel(icon: "pencil") }.buttonStyle(.plain).foregroundStyle(Theme.quiet).accessibilityLabel("Edit \(Day.words(session.day))")
                }
                .padding(.leading, 16).padding(.trailing, 6).padding(.top, 6)
                Text(numbers(session)).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).padding(.horizontal, 16).padding(.bottom, 8)
                let names = Self.named(session.sets)
                ForEach(session.sets) { item in
                    HStack(spacing: 10) {
                        Text(names[item.id] ?? "").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).frame(width: 46, alignment: .leading)
                        Text(setText(item.weight, item.reps)).font(.spot(17, .bold)).foregroundStyle(item.drop ? Theme.quiet : Theme.text).monospacedDigit()
                        Spacer(minLength: 0)
                        if let rest = item.rest { Text("\(clock(Double(rest))) rest").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).monospacedDigit() }
                        Button { deleting = (session.day, item) } label: { IconLabel(icon: "trash", size: 15) }.buttonStyle(.plain).foregroundStyle(Theme.quiet)
                            .accessibilityLabel("Delete \(names[item.id] ?? "set"), \(setText(item.weight, item.reps))")
                    }
                    .padding(.leading, 16).padding(.trailing, 6)
                }
            }
            .padding(.bottom, 8)
        }
    }

    /// "Set 1", "Set 2", "Drop".
    static func named(_ sets: [LiftDetail.Session.Item]) -> [Int: String] {
        var names: [Int: String] = [:], count = 0
        for item in sets {
            if !item.drop { count += 1 }
            names[item.id] = item.drop ? "Drop" : "Set \(count)"
        }
        return names
    }

    private func numbers(_ session: LiftDetail.Session) -> String {
        ["Est. max \(session.max.estimate) kg", "volume \(session.volume.whole) kg", session.rest.map { "\(clock(Double($0))) average rest" }].compactMap { $0 }.joined(separator: " · ")
    }

    private func equipment(_ lift: LiftDetail) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            SectionTitle(words: "Equipment")
            Picker("\(lift.name) is done with", selection: Binding { lift.equipment } set: { change($0) }) {
                Text("Barbell").tag("barbell")
                Text("Dumbbells").tag("dumbbell")
                Text("Other").tag("other")
            }
            .pickerStyle(.segmented)
            Text("This decides the picture for this lift. For dumbbells, log the weight of one dumbbell. Your sets don't change.").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
        }
        .padding(.top, 14)
    }

    // MARK: Changes

    private func load() async {
        problem = nil
        do {
            lift = try await gym.api.lift(id)
        } catch Problem.said(let words) {
            // Its last set was deleted, or it was given another name.
            if lift == nil { problem = words } else { dismiss() }
        } catch {
            if lift == nil { problem = error.localizedDescription }
        }
    }

    private func edit(_ day: String) {
        Task {
            do { editing = try await gym.api.workout(day) } catch { gym.meet(error) }
        }
    }

    private func change(_ equipment: String) {
        let before = lift?.equipment
        lift?.equipment = equipment
        Task {
            do {
                try await gym.api.set(equipment: equipment, for: id)
                await gym.loadExercises()
                await load()
            } catch {
                if let before { lift?.equipment = before }
                gym.meet(error)
            }
        }
    }
}

/// How a lift is going. Touch it for a day.
struct LiftChart: View {
    enum Measure: String, CaseIterable, Identifiable {
        case max = "Est. max", heaviest = "Heaviest", volume = "Volume"
        var id: Self { self }

        var about: String {
            switch self {
            case .max: "Your best estimated one-rep max at each workout, using the Epley formula."
            case .heaviest: "The heaviest set of each workout."
            case .volume: "Weight times reps, added up for each workout."
            }
        }

        func value(_ session: LiftDetail.Session) -> Double {
            switch self {
            case .max: session.max
            case .heaviest: session.heaviest
            case .volume: session.volume
            }
        }
    }

    /// Oldest first.
    var sessions: [LiftDetail.Session]
    @State private var measure = Measure.max
    @State private var picked: Date?

    private var shown: LiftDetail.Session? {
        guard let picked else { return nil }
        return sessions.min { abs($0.date.timeIntervalSince(picked)) < abs($1.date.timeIntervalSince(picked)) }
    }

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 13) {
                Picker("Show", selection: $measure) { ForEach(Measure.allCases) { Text($0.rawValue).tag($0) } }.pickerStyle(.segmented)
                VStack(alignment: .leading, spacing: 1) {
                    Text(shown.map { words(measure.value($0)) } ?? "Best \(words(sessions.map(measure.value).max() ?? 0))").font(.spot(21, .black)).foregroundStyle(Theme.text)
                    Text(shown.map { "\(Day.words($0.day)), best set \(setText($0.best.weight, $0.best.reps))" } ?? "Touch the chart for a day.")
                        .font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                }
                chart
                Text(measure.about).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            }
        }
    }

    private func words(_ value: Double) -> String { measure == .volume ? "\(value.whole) kg" : "\(value.plain) kg" }

    private var chart: some View {
        let values = sessions.map(measure.value), low = values.min() ?? 0, high = values.max() ?? 1, room = max((high - low) * 0.18, high * 0.02)
        let floor = max(0, low - room)
        return Chart {
            ForEach(sessions) { session in
                AreaMark(x: .value("Day", session.date), yStart: .value("Lowest", floor), yEnd: .value(measure.rawValue, measure.value(session)))
                    .foregroundStyle(LinearGradient(colors: [Theme.lime.opacity(0.22), Theme.lime.opacity(0.01)], startPoint: .top, endPoint: .bottom))
                LineMark(x: .value("Day", session.date), y: .value(measure.rawValue, measure.value(session)))
                    .foregroundStyle(Theme.lime).lineStyle(.init(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
                if (session.record && measure == .max) || sessions.count == 1 {
                    PointMark(x: .value("Day", session.date), y: .value(measure.rawValue, measure.value(session))).foregroundStyle(Theme.lime).symbolSize(48)
                }
            }
            if let shown {
                RuleMark(x: .value("Day", shown.date)).foregroundStyle(Theme.line)
                PointMark(x: .value("Day", shown.date), y: .value(measure.rawValue, measure.value(shown))).foregroundStyle(Theme.text).symbolSize(95)
            }
        }
        .chartXSelection(value: $picked)
        .chartXScale(range: .plotDimension(startPadding: 6, endPadding: 14))
        .chartYScale(domain: floor...(high + room))
        .chartYAxis {
            AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) {
                AxisGridLine().foregroundStyle(Theme.line.opacity(0.4))
                AxisValueLabel().foregroundStyle(Theme.quiet)
            }
        }
        .chartXAxis {
            AxisMarks(preset: .aligned, values: .automatic(desiredCount: 4)) { AxisValueLabel(format: .dateTime.day().month(.abbreviated)).foregroundStyle(Theme.quiet) }
        }
        .frame(height: 220)
        .accessibilityLabel("Chart of \(measure.rawValue.lowercased()) over \(plural(sessions.count, "workout"))")
    }
}

private struct LogKey: EnvironmentKey {
    static let defaultValue: @MainActor (Exercise) -> Void = { _ in }
}

extension EnvironmentValues {
    /// Opens the logging sheet for an exercise, from anywhere.
    var log: @MainActor (Exercise) -> Void {
        get { self[LogKey.self] }
        set { self[LogKey.self] = newValue }
    }
}
