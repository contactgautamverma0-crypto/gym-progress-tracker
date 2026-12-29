import SwiftUI

struct WorkoutRow: View {
    var item: WorkoutSummary

    var body: some View {
        Card(padding: 14) {
            HStack(spacing: 13) {
                DayTile(day: item.day)
                VStack(alignment: .leading, spacing: 2) {
                    Text(item.title).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    if !item.exercises.isEmpty { Text(item.exercises.joined(separator: ", ")).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).lineLimit(2) }
                    Text(details).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).lineLimit(1)
                    if item.records > 0 {
                        Label(plural(item.records, "record"), systemImage: "trophy.fill").font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.lime)
                    }
                }
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
                Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
            }
        }
        .contentShape(.rect)
        .accessibilityElement(children: .combine)
    }

    private var details: String {
        ((item.sets > 0 ? ["\(plural(item.sets, "set")), up to \(item.heaviest.plain) kg"] : []) + item.cardio).joined(separator: " · ")
    }
}

/// "Dec 28" as a little calendar page.
struct DayTile: View {
    var day: String

    var body: some View {
        let date = Day.date(day)
        VStack(spacing: 0) {
            Text(date.formatted(.dateTime.month(.abbreviated))).font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(Theme.quiet)
            Text(date.formatted(.dateTime.day())).font(.spot(20, .black, relativeTo: .title3)).foregroundStyle(Theme.text)
        }
        .minimumScaleFactor(0.7).lineLimit(1)
        .frame(width: 48, height: 52).background(Theme.raised, in: .rect(cornerRadius: 14))
        .accessibilityElement(children: .ignore).accessibilityLabel(Day.words(day))
    }
}

/// Every workout, newest first. More load as you scroll.
struct WorkoutsView: View {
    @Environment(Gym.self) private var gym
    @State private var older: [WorkoutSummary] = []
    @State private var finished = false
    @State private var loading = false

    private var all: [WorkoutSummary] {
        let first = gym.home?.workouts ?? []
        return first + older.filter { $0.day < (first.last?.day ?? "9") }
    }

    var body: some View {
        ScrollView {
            LazyVStack(spacing: 10) {
                if all.isEmpty { Text("Your workouts show up here once you've logged one.").font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 60) }
                ForEach(all) { item in
                    NavigationLink { WorkoutView(summary: item) } label: { WorkoutRow(item: item) }.buttonStyle(.plain)
                        .onAppear { if item.day == all.last?.day { Task { await more() } } }
                }
                if loading { ProgressView().padding(20) }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle("Workouts").navigationBarTitleDisplayMode(.inline)
    }

    private func more() async {
        guard !loading, !finished, let last = all.last?.day else { return }
        loading = true
        defer { loading = false }
        do {
            let found = try await gym.api.workouts(before: last)
            finished = found.isEmpty
            older += found
        } catch {
            gym.meet(error)
        }
    }
}

struct WorkoutView: View {
    @Environment(Gym.self) private var gym
    @Environment(Route.self) private var route
    @Environment(\.dismiss) private var dismiss
    @State private var summary: WorkoutSummary
    @State private var detail: WorkoutDetail?
    @State private var problem: String?
    @State private var editing = false

    init(summary: WorkoutSummary) { _summary = State(initialValue: summary) }

    var body: some View {
        ScrollView {
            VStack(spacing: 12) {
                if summary.sets > 0 {
                    Card {
                        HStack {
                            Stat(value: "\(summary.sets)", label: summary.sets == 1 ? "set" : "sets")
                            Stat(value: "\(summary.heaviest.plain) kg", label: "heaviest")
                            Stat(value: "\(summary.records)", label: summary.records == 1 ? "record" : "records")
                        }
                    }
                }
                ForEach(summary.cardio, id: \.self) { words in
                    Card { Label(words, systemImage: "figure.run").font(.spot(17, .bold)).foregroundStyle(Theme.text) }
                }
                if summary.sets > 0 {
                    Button { route.open(PhotoStart(which: summary.day)) } label: { RowLabel(name: "Put it on a photo", icon: "camera.fill") }
                        .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20))
                }
                if let detail {
                    ForEach(detail.exercises) { entry in card(entry) }
                } else if summary.sets > 0 {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle("\(summary.title), \(Day.inWords(summary.day))")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            if detail != nil { ToolbarItem(placement: .topBarTrailing) { Button("Edit") { editing = true }.font(.spot(17, .bold)).accessibilityIdentifier("edit-workout") } }
        }
        .sheet(isPresented: $editing) {
            if let detail {
                WorkoutEditor(workout: detail) { answer in
                    if answer.left, answer.day == summary.day { Task { await load() } } else { dismiss() }
                }
            }
        }
        .task(id: gym.edits) { await load() }
    }

    private func card(_ entry: WorkoutDetail.Entry) -> some View {
        NavigationLink { LiftView(id: entry.id, name: entry.name) } label: {
            Card {
                HStack(alignment: .top, spacing: 13) {
                    LiftPicture(path: entry.picture)
                    VStack(alignment: .leading, spacing: 6) {
                        HStack(spacing: 7) {
                            Text(entry.name).font(.spot(17, .bold)).foregroundStyle(Theme.text).multilineTextAlignment(.leading)
                            if entry.record { Image(systemName: "trophy.fill").font(.footnote).foregroundStyle(Theme.lime).accessibilityLabel("New record") }
                        }
                        ForEach(entry.sets) { item in
                            Text((item.drop ? "Drop: " : "") + setText(item.weight, item.reps))
                                .font(.spot(16)).foregroundStyle(item.drop ? Theme.quiet : Theme.text).monospacedDigit()
                        }
                    }
                    Spacer(minLength: 0)
                    Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet).padding(.top, 5)
                }
            }
        }
        .buttonStyle(.plain)
    }

    private func load() async {
        guard summary.sets > 0 else { return }
        problem = nil
        do {
            let fresh = try await gym.api.workout(summary.day)
            detail = fresh
            let sets = fresh.exercises.flatMap(\.sets).filter { !$0.drop }
            summary.sets = sets.count
            summary.heaviest = sets.map(\.weight).max() ?? 0
            summary.records = fresh.exercises.filter(\.record).count
        } catch {
            if detail == nil { problem = error.localizedDescription }
        }
    }
}

/// Fix a workout: its date, an exercise, a set's weight or reps, or take some sets out.
struct WorkoutEditor: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var workout: WorkoutDetail
    var saved: (WorkoutEdited) -> Void
    @State private var date: Date
    @State private var edit: WorkoutEdit
    @State private var renaming: Renaming?
    @State private var saving = false
    @State private var problem: String?

    private struct Renaming: Identifiable { var id: Int }

    init(workout: WorkoutDetail, saved: @escaping (WorkoutEdited) -> Void) {
        self.workout = workout
        self.saved = saved
        _date = State(initialValue: Day.date(workout.day))
        let exercises = workout.exercises.map { entry in
            let sets = entry.sets.map { WorkoutEdit.Item(id: $0.id, weight: $0.weight, reps: $0.reps, drop: $0.drop, delete: false) }
            return WorkoutEdit.Exercise(id: entry.id, name: entry.name, sets: sets)
        }
        _edit = State(initialValue: WorkoutEdit(day: workout.day, exercises: exercises))
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Card(padding: 13) {
                        DatePicker("Date", selection: $date, in: ...Date.now, displayedComponents: .date).font(.spot(17, .bold)).foregroundStyle(Theme.text).tint(Theme.lime)
                    }
                    ForEach($edit.exercises, id: \.id) { $exercise in lift($exercise) }
                    Text("Tap a set's number to make it a drop set. Sets you tap the bin on are deleted when you save.")
                        .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                }
                .padding(16).column()
            }
            .scrollDismissesKeyboard(.interactively)
            .screen()
            .footer {
                if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                Button(action: save) { if saving { ProgressView().tint(Theme.onLime) } else { Text("Save changes") } }
                    .buttonStyle(BigButton()).disabled(saving).accessibilityIdentifier("save-workout")
            }
            .navigationTitle("Edit workout").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
            .sheet(item: $renaming) { which in
                AddExercise(title: "Change the exercise") { name in
                    if let at = edit.exercises.firstIndex(where: { $0.id == which.id }) { edit.exercises[at].name = name }
                }
            }
        }
        .presentationBackground(Theme.background)
        .interactiveDismissDisabled(saving)
    }

    private func lift(_ exercise: Binding<WorkoutEdit.Exercise>) -> some View {
        Card(padding: 14) {
            VStack(alignment: .leading, spacing: 8) {
                Button { renaming = Renaming(id: exercise.wrappedValue.id) } label: {
                    HStack {
                        Text(exercise.wrappedValue.name).font(.spot(18, .black)).foregroundStyle(Theme.text).multilineTextAlignment(.leading)
                        Spacer()
                        Text("Change").font(.spot(15, .bold)).foregroundStyle(Theme.lime)
                    }
                    .frame(minHeight: 40).contentShape(.rect)
                }
                .buttonStyle(.plain).accessibilityLabel("\(exercise.wrappedValue.name). Change the exercise")
                ForEach(exercise.sets, id: \.id) { $item in
                    let at = exercise.wrappedValue.sets.firstIndex { $0.id == item.id } ?? 0
                    SetEditor(number: at + 1, item: $item)
                }
            }
        }
    }

    private func save() {
        saving = true
        problem = nil
        edit.day = Day.text(date)
        Task {
            defer { saving = false }
            do {
                let answer = try await gym.api.save(edit, of: workout.day)
                await gym.changedLog()
                if let badge = answer.badges.first { gym.say("Badge unlocked: \(badge)", .record) } else { gym.say(answer.changed == 0 ? "Nothing changed" : answer.left ? "Workout saved" : "Workout deleted") }
                dismiss()
                saved(answer)
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

struct SetEditor: View {
    var number: Int
    @Binding var item: WorkoutEdit.Item

    var body: some View {
        HStack(spacing: 8) {
            Button { if number > 1 { item.drop.toggle() } } label: {
                Text(item.drop ? "Drop" : "Set \(number)").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(item.drop ? Theme.lime : Theme.quiet)
                    .frame(width: 52, alignment: .leading).frame(minHeight: 46).contentShape(.rect)
            }
            .accessibilityHint(number > 1 ? "Switches between a set and a drop" : "")
            SmallBox(unit: "kg", whole: false, name: "Set \(number) weight", value: Binding { item.weight } set: { item.weight = $0 ?? 0 })
            SmallBox(unit: "reps", whole: true, name: "Set \(number) reps", value: Binding { Double(item.reps) } set: { item.reps = Int($0 ?? 0) })
            Button { withAnimation(.snappy) { item.delete.toggle() } } label: { IconLabel(icon: item.delete ? "arrow.uturn.backward" : "trash") }
                .foregroundStyle(item.delete ? Theme.lime : Theme.quiet).accessibilityLabel(item.delete ? "Keep set \(number)" : "Delete set \(number)")
        }
        .buttonStyle(.plain)
        .opacity(item.delete ? 0.45 : 1)
    }
}

/// A number you type, with its unit inside the box. Empty means it wasn't filled in.
struct SmallBox: View {
    var unit: String
    var whole: Bool
    var name: String
    var fill = Theme.raised
    @Binding var value: Double?
    @State private var typing = ""
    @FocusState private var focused: Bool

    var body: some View {
        HStack(spacing: 4) {
            TextField("–", text: $typing).keyboardType(whole ? .numberPad : .decimalPad).focused($focused)
                .font(.spot(18, .black)).foregroundStyle(Theme.text).multilineTextAlignment(.leading).accessibilityLabel(name)
            Text(unit).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).fixedSize()
        }
        .padding(.horizontal, 12).frame(minHeight: 46)
        .background(fill, in: .rect(cornerRadius: 14))
        .contentShape(.rect).onTapGesture { focused = true }
        .onAppear { typing = value?.plain ?? "" }
        .onChange(of: typing) { _, now in
            guard focused else { return }
            value = Double(now.replacingOccurrences(of: ",", with: ".")).map { whole ? min(10_000, $0).rounded(.down) : min(10_000, $0) }
        }
        .onChange(of: value) { _, now in if !focused { typing = now?.plain ?? "" } }
        .onChange(of: focused) { _, now in if !now { typing = value?.plain ?? "" } }
        .toolbar { KeyboardDone(focused: focused) { focused = false } }
    }
}
