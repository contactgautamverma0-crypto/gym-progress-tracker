import SwiftUI

/// Your week. Tap a day to change it, or drag a workout to another day.
struct PlanView: View {
    @Environment(Gym.self) private var gym
    @State private var plan: WeekPlan? = Shelf.read("plan")
    @State private var problem: String?
    @State private var editing: WeekPlan.Day?

    var body: some View {
        List {
            if let plan {
                Section {
                    ForEach(plan.days) { day in
                        Button { editing = day } label: { row(day) }.buttonStyle(.plain)
                            .accessibilityIdentifier("day-\(day.weekday)")
                    }
                    .onMove(perform: move)
                } footer: {
                    Text("Tap a day to change it. Hold and drag a workout to move it to another day.").font(.spot(14, relativeTo: .footnote))
                }
                .listRowBackground(Theme.card)
            } else if let problem {
                Text(problem).foregroundStyle(Theme.quiet).listRowBackground(Color.clear)
            } else {
                ProgressView().frame(maxWidth: .infinity).listRowBackground(Color.clear)
            }
        }
        .scrollContentBackground(.hidden)
        .screen()
        .navigationTitle("Your week")
        .navigationBarTitleDisplayMode(.inline)
        .sheet(item: $editing) { day in
            if let plan { PlanDayView(plan: plan, day: day) { take($0) } }
        }
        .task {
            do { take(try await gym.api.plan(), changed: false) } catch { problem = error.localizedDescription }
        }
    }

    private func row(_ day: WeekPlan.Day) -> some View {
        HStack(spacing: 14) {
            Text(Day.name(day.weekday).prefix(3)).font(.spot(15, .black)).foregroundStyle(day.weekday == Day.weekday() ? Theme.lime : Theme.quiet)
                .frame(width: 38, alignment: .leading)
            VStack(alignment: .leading, spacing: 2) {
                Text(day.title).font(.spot(17, .bold)).foregroundStyle(day.rest ? Theme.quiet : Theme.text)
                if !day.rest {
                    Text((day.exercises + day.cardio.map(machine)).joined(separator: ", ")).font(.spot(14, relativeTo: .footnote))
                        .foregroundStyle(Theme.quiet).lineLimit(2)
                }
            }
            Spacer(minLength: 0)
            Image(systemName: "line.3.horizontal").font(.system(size: 14, weight: .bold)).foregroundStyle(Theme.line).accessibilityHidden(true)
        }
        .frame(minHeight: 52).contentShape(.rect)
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(Day.name(day.weekday)): \(day.title)")
    }

    private func machine(_ key: String) -> String { plan?.cardio.first { $0.key == key }?.name ?? key }

    private func take(_ fresh: WeekPlan, changed: Bool = true) {
        plan = fresh
        Shelf.write("plan", fresh)
        if changed { Task { await gym.refresh() } }
    }

    private func move(from: IndexSet, to: Int) {
        let order = WeekPlan.order(moving: from, to: to), before = plan
        guard order != Array(0..<7), let days = plan?.days else { return }
        plan?.days = order.enumerated().map { at, was in
            var day = days[was]
            day.weekday = at
            return day
        }
        Task {
            do { take(try await gym.api.reorder(order)) } catch {
                plan = before
                gym.say(error.localizedDescription, .problem)
            }
        }
    }
}

/// One day: what it trains, then which exercises.
struct PlanDayView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var plan: WeekPlan
    @State var day: WeekPlan.Day
    var saved: (WeekPlan) -> Void
    @State private var adding = false
    @State private var saving = false
    @State private var problem: String?

    /// What there is to choose from: the exercises for the chosen parts, and any others already on the day.
    private var options: [WeekPlan.Option] {
        var seen = Set<String>()
        let fromParts = plan.parts.filter { day.parts.contains($0.key) }.flatMap(\.options)
        let known = Dictionary(gym.exercises.map { ($0.name.lowercased(), $0.picture) }) { first, _ in first }
        let extra = day.exercises.map { name in WeekPlan.Option(name: name, picture: known[name.lowercased()] ?? nil, yours: false) }
        return (fromParts + extra).filter { seen.insert($0.name.lowercased()).inserted }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    SectionTitle(words: "What are you training?")
                    Flow(spacing: 8) {
                        ForEach(plan.parts) { part in pill(part.name, on: day.parts.contains(part.key)) { toggle(part) } }
                    }
                    if day.parts.contains("cardio") {
                        SectionTitle(words: "Cardio")
                        Flow(spacing: 8) {
                            ForEach(plan.cardio) { machine in
                                pill(machine.name, on: day.cardio.contains(machine.key)) { flip(machine.key, in: \.cardio) }
                            }
                        }
                    }
                    if !options.isEmpty {
                        SectionTitle(words: "Exercises")
                        VStack(spacing: 0) { ForEach(options) { option($0) } }.background(Theme.card, in: .rect(cornerRadius: 22))
                    }
                    Button { adding = true } label: { Label("Add another exercise", systemImage: "plus").font(.spot(17, .bold)).frame(minHeight: 44) }
                        .buttonStyle(.plain).foregroundStyle(Theme.lime)
                    if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                }
                .padding(16).column()
            }
            .screen()
            .safeAreaInset(edge: .bottom) {
                Button(action: save) { Text(day.rest ? "Save as a rest day" : "Save \(plural(day.exercises.count + day.cardio.count, "exercise"))") }
                    .buttonStyle(BigButton()).disabled(saving).padding(.horizontal, 16).padding(.vertical, 10)
                    .accessibilityIdentifier("save-day")
            }
            .navigationTitle(Day.name(day.weekday))
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
            .sheet(isPresented: $adding) {
                AddExercise { name in
                    if !day.exercises.contains(where: { $0.caseInsensitiveCompare(name) == .orderedSame }) { day.exercises.append(name) }
                }
            }
        }
        .presentationBackground(Theme.background)
        .interactiveDismissDisabled(saving)
        .task { if gym.exercises.isEmpty { await gym.loadExercises() } }
    }

    private func pill(_ name: String, on: Bool, _ tap: @escaping () -> Void) -> some View {
        Button(name, action: tap)
            .font(.spot(16, .bold)).foregroundStyle(on ? Theme.onLime : Theme.text)
            .padding(.horizontal, 16).frame(minHeight: 44)
            .background(on ? Theme.lime : Theme.card, in: .capsule)
            .buttonStyle(.plain).accessibilityAddTraits(on ? .isSelected : [])
    }

    private func option(_ item: WeekPlan.Option) -> some View {
        let on = day.exercises.contains { $0.caseInsensitiveCompare(item.name) == .orderedSame }
        return Button {
            if on { day.exercises.removeAll { $0.caseInsensitiveCompare(item.name) == .orderedSame } } else { day.exercises.append(item.name) }
        } label: {
            HStack(spacing: 13) {
                LiftPicture(path: item.picture, size: 48)
                VStack(alignment: .leading, spacing: 1) {
                    Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    if item.yours { Text("You've done this").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet) }
                }
                Spacer(minLength: 4)
                Image(systemName: on ? "checkmark.circle.fill" : "circle").font(.system(size: 24)).foregroundStyle(on ? Theme.lime : Theme.line)
            }
            .padding(.horizontal, 13).padding(.vertical, 8).contentShape(.rect)
        }
        .buttonStyle(.plain).accessibilityAddTraits(on ? .isSelected : [])
    }

    private func flip(_ key: String, in list: WritableKeyPath<WeekPlan.Day, [String]>) {
        if day[keyPath: list].contains(key) { day[keyPath: list].removeAll { $0 == key } } else { day[keyPath: list].append(key) }
    }

    /// Choosing a part ticks its usual exercises. Taking it off takes off the ones only it had.
    private func toggle(_ part: WeekPlan.Part) {
        let adding = !day.parts.contains(part.key)
        flip(part.key, in: \.parts)
        if part.key == "cardio" {
            if !adding { day.cardio = [] }
            return
        }
        if adding {
            for item in part.options.prefix(part.usual) where !day.exercises.contains(item.name) { day.exercises.append(item.name) }
        } else {
            let others = Set(plan.parts.filter { day.parts.contains($0.key) }.flatMap(\.options).map(\.name))
            let gone = Set(part.options.map(\.name)).subtracting(others)
            day.exercises.removeAll(where: gone.contains)
        }
    }

    private func save() {
        saving = true
        problem = nil
        Task {
            defer { saving = false }
            do {
                let fresh = try await gym.api.save(day)
                saved(fresh)
                gym.say("Saved \(Day.name(day.weekday)): \(fresh.days[day.weekday].title.lowercased())")
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// The whole exercise list, to add one to a day.
struct AddExercise: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var add: (String) -> Void
    @State private var search = ""

    var body: some View {
        NavigationStack {
            List(ExercisesView.matching(gym.exercises, search, group: nil)) { item in
                Button { add(item.name); dismiss() } label: { ExerciseRow(item: item) }
                    .buttonStyle(.plain).listRowBackground(Color.clear).listRowSeparator(.hidden)
            }
            .listStyle(.plain).scrollContentBackground(.hidden).screen()
            .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "Find an exercise")
            .autocorrectionDisabled()
            .navigationTitle("Add an exercise").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
        .presentationBackground(Theme.background)
    }
}

/// Puts things side by side, and on a new line when they don't fit.
struct Flow: Layout {
    var spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let places = place(subviews, width: proposal.width ?? .infinity)
        return CGSize(width: proposal.width ?? places.width, height: places.height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for (view, point) in zip(subviews, place(subviews, width: bounds.width).points) {
            view.place(at: CGPoint(x: bounds.minX + point.x, y: bounds.minY + point.y), proposal: .unspecified)
        }
    }

    private func place(_ subviews: Subviews, width: CGFloat) -> (points: [CGPoint], width: CGFloat, height: CGFloat) {
        var points: [CGPoint] = [], x: CGFloat = 0, y: CGFloat = 0, line: CGFloat = 0, widest: CGFloat = 0
        for view in subviews {
            let size = view.sizeThatFits(.unspecified)
            if x > 0, x + size.width > width {
                x = 0
                y += line + spacing
                line = 0
            }
            points.append(CGPoint(x: x, y: y))
            x += size.width + spacing
            widest = max(widest, x - spacing)
            line = max(line, size.height)
        }
        return (points, widest, y + line)
    }
}
