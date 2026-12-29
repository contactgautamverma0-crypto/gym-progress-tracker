import SwiftUI

struct ExercisesView: View {
    @Environment(Gym.self) private var gym
    @Environment(Route.self) private var route
    @Environment(\.log) private var log
    @State private var search = ""
    @State private var group: String?
    @State private var filtering = false
    /// The exercise whose guide is open.
    @State private var guide: String?

    static let yours = "Yours"

    /// What else the list is narrowed down to.
    struct Filter: Equatable {
        var muscle: String?
        var kinds: Set<String> = []

        static let muscles = [
            ("chest", "Chest"), ("back", "Back"), ("shoulders", "Shoulders"), ("biceps", "Biceps"), ("triceps", "Triceps"), ("abs", "Abs"), ("quads", "Quads"),
            ("hamstrings", "Hamstrings"), ("glutes", "Glutes"), ("calves", "Calves"), ("traps", "Traps"), ("forearms", "Forearms"), ("obliques", "Obliques"),
            ("lower_back", "Lower back"), ("adductors", "Inner thighs"),
        ]
        static let equipment = [
            ("barbell", "Barbell"), ("dumbbell", "Dumbbells"), ("cable", "Cable"), ("machine", "Machine"), ("bodyweight", "Bodyweight"), ("kettlebell", "Kettlebell"),
        ]

        var on: Bool { muscle != nil || !kinds.isEmpty }
        var name: String? { muscle.flatMap { picked in Self.muscles.first { $0.0 == picked }?.1 } }

        /// 0 when it's for that muscle, 1 when it only helps, or nil when it's neither.
        func rank(_ item: Exercise) -> Int? {
            if !kinds.isEmpty, !kinds.contains(item.kind ?? "") { return nil }
            guard let muscle else { return 0 }
            if item.areas?.contains(muscle) == true { return 0 }
            return item.helps?.contains(muscle) == true ? 1 : nil
        }

        func narrowed(_ all: [Exercise]) -> [Exercise] {
            guard on else { return all }
            let ranked = all.compactMap { item in rank(item).map { (item: item, rank: $0) } }
            return ranked.filter { $0.rank == 0 }.map(\.item) + ranked.filter { $0.rank == 1 }.map(\.item)
        }
    }

    private var groups: [String] {
        var seen = Set<String>()
        let all = gym.exercises.map(\.group).filter { $0 != Self.yours && seen.insert($0).inserted }
        return (gym.exercises.contains(where: \.yours) ? [Self.yours] : []) + all
    }

    /// Every word typed has to be in the name, another name, or the group.
    static func matching(_ all: [Exercise], _ search: String, group: String?) -> [Exercise] {
        let words = search.lowercased().split(separator: " ")
        let found = all.filter { item in
            guard group == nil || (group == yours ? item.yours : item.group == group) else { return false }
            let text = "\(item.name) \(item.words) \(item.group)".lowercased()
            return words.allSatisfy { text.contains($0) }
        }
        guard let first = words.first else { return found }
        return found.enumerated().sorted { one, other in
            let a = one.element.name.lowercased().hasPrefix(first), b = other.element.name.lowercased().hasPrefix(first)
            return a == b ? one.offset < other.offset : a
        }.map(\.element)
    }

    private var typed: Exercise? {
        let name = search.trimmingCharacters(in: .whitespaces)
        guard name.count > 1, !gym.exercises.contains(where: { $0.name.caseInsensitiveCompare(name) == .orderedSame }) else { return nil }
        return Exercise(name: name.prefix(1).uppercased() + name.dropFirst(), equipment: "other", group: Self.yours, words: "", yours: false)
    }

    private var filter: Filter { route.filter }

    var body: some View {
        @Bindable var route = route
        NavigationStack {
            let found = filter.narrowed(Self.matching(gym.exercises, search, group: group))
            List {
                ScrollView(.horizontal) {
                    HStack(spacing: 8) {
                        chip("All", nil)
                        ForEach(groups, id: \.self) { chip($0, $0) }
                    }
                    .padding(.horizontal, 16)
                }
                .scrollIndicators(.hidden)
                .listRowInsets(EdgeInsets(top: 4, leading: 0, bottom: 4, trailing: 0))
                .row()
                if filter.on {
                    HStack {
                        Text("\(plural(found.count, "exercise"))\(filter.name.map { " for \($0.lowercased())" } ?? "")").font(.spot(16, .bold)).foregroundStyle(Theme.text)
                        Spacer()
                        Button("Clear") { route.filter = Filter() }.buttonStyle(ChipStyle())
                    }
                    .row()
                }
                if search.isEmpty, group == nil, !filter.on {
                    NavigationLink { CardioView() } label: {
                        HStack(spacing: 13) {
                            Image(systemName: "figure.run").font(.system(size: 22, weight: .bold)).foregroundStyle(Theme.onLime)
                                .frame(width: 52, height: 52).background(Theme.lime, in: .rect(cornerRadius: 13))
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Cardio").font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                Text("Treadmill, stairs, bike and more").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                            }
                        }
                    }
                    .accessibilityIdentifier("cardio")
                    .row()
                }
                ForEach(found) { item in
                    HStack(spacing: 0) {
                        Button { log(item) } label: { ExerciseRow(item: item) }.buttonStyle(.plain)
                        if item.picture != nil {
                            Button { guide = item.name } label: { IconLabel(icon: "info.circle", size: 20) }
                                .buttonStyle(.plain).foregroundStyle(Theme.quiet).accessibilityLabel("How to do \(item.name)")
                        }
                    }
                    .row()
                }
                if let typed {
                    Button { log(typed) } label: {
                        Label("Log \"\(typed.name)\" as a new exercise", systemImage: "plus.circle.fill")
                            .font(.spot(16, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 48)
                    }
                    .row()
                } else if found.isEmpty, !gym.exercises.isEmpty {
                    Text("Nothing matches that. Try fewer filters.").font(.spot(17)).foregroundStyle(Theme.quiet).padding(.vertical, 20).row()
                }
                if !found.isEmpty {
                    Text("Pictures: [Exercise data by RepDB (repdb.co)](https://repdb.co)").font(.spot(13, relativeTo: .footnote)).foregroundStyle(Theme.quiet).row()
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .scrollDismissesKeyboard(.immediately)
            .screen()
            .overlay { if gym.exercises.isEmpty { ProgressView() } }
            .navigationTitle("Log a set")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { filtering = true } label: {
                        Label("Filter", systemImage: filter.on ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
                    }
                    .accessibilityIdentifier("filter")
                }
            }
            .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "Find an exercise")
            .autocorrectionDisabled()
            .navigationDestination(item: $guide) { GuideView(name: $0) }
            .sheet(isPresented: $filtering) { FilterView(filter: $route.filter, count: filter.narrowed(Self.matching(gym.exercises, search, group: group)).count) }
            .task(id: gym.edits) { await gym.loadExercises() }
        }
    }

    private func chip(_ name: String, _ value: String?) -> some View {
        Chip(name: name, on: group == value) { group = value }
    }
}

private extension View {
    func row() -> some View { listRowBackground(Color.clear).listRowSeparator(.hidden) }
}

struct ExerciseRow: View {
    var item: Exercise

    var body: some View {
        HStack(spacing: 13) {
            LiftPicture(path: item.picture, size: 52)
            VStack(alignment: .leading, spacing: 2) {
                Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                Text(item.last.map { "Last best \(setText($0.weight, $0.reps))" } ?? item.group)
                    .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            .multilineTextAlignment(.leading)
            Spacer(minLength: 0)
        }
        .contentShape(.rect)
    }
}

/// Tap a muscle on the body, and pick what you've got to train with.
struct FilterView: View {
    @Environment(\.dismiss) private var dismiss
    @Binding var filter: ExercisesView.Filter
    var count: Int

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    HStack(alignment: .firstTextBaseline) {
                        SectionTitle(words: "Muscle")
                        if let name = filter.name { Text(name).font(.spot(17, .bold)).foregroundStyle(Theme.lime).fixedSize() }
                    }
                    Card {
                        HStack(spacing: 24) {
                            BodyMap(front: true, levels: lit, picked: pick)
                            BodyMap(front: false, levels: lit, picked: pick)
                        }
                        .frame(maxWidth: 330).frame(maxWidth: .infinity)
                    }
                    Flow(spacing: 8) {
                        ForEach(ExercisesView.Filter.muscles, id: \.0) { key, name in Chip(name: name, on: filter.muscle == key) { pick(key) } }
                    }
                    SectionTitle(words: "Equipment").padding(.top, 8)
                    Flow(spacing: 8) {
                        ForEach(ExercisesView.Filter.equipment, id: \.0) { key, name in
                            Chip(name: name, on: filter.kinds.contains(key)) {
                                if filter.kinds.contains(key) { filter.kinds.remove(key) } else { filter.kinds.insert(key) }
                            }
                        }
                    }
                }
                .padding(16).column()
            }
            .screen()
            .safeAreaInset(edge: .bottom) {
                Button("Show \(plural(count, "exercise"))") { dismiss() }.buttonStyle(BigButton()).padding(.horizontal, 16).padding(.vertical, 10).accessibilityIdentifier("show-exercises")
            }
            .navigationTitle("Find an exercise").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Clear") { filter = .init() }.disabled(!filter.on) } }
        }
        .presentationBackground(Theme.background)
    }

    private var lit: [String: Int] { filter.muscle.map { [$0: 4] } ?? [:] }

    private func pick(_ key: String) { filter.muscle = filter.muscle == key ? nil : key }
}
