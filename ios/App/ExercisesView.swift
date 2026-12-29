import SwiftUI

struct ExercisesView: View {
    @Environment(Gym.self) private var gym
    var log: (Exercise) -> Void
    @State private var search = ""
    @State private var group: String?

    static let yours = "Yours"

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

    var body: some View {
        NavigationStack {
            let found = Self.matching(gym.exercises, search, group: group)
            List {
                ScrollView(.horizontal) {
                    HStack(spacing: 8) {
                        chip("All", nil)
                        ForEach(groups, id: \.self) { chip($0, $0) }
                    }
                    .padding(.horizontal, 16)
                }
                .scrollIndicators(.hidden)
                .listRowInsets(EdgeInsets())
                .row()
                if search.isEmpty, group == nil {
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
                    Button { log(item) } label: { ExerciseRow(item: item) }.buttonStyle(.plain).row()
                }
                if let typed {
                    Button { log(typed) } label: {
                        Label("Log \"\(typed.name)\" as a new exercise", systemImage: "plus.circle.fill")
                            .font(.spot(16, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 48)
                    }
                    .row()
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .scrollDismissesKeyboard(.immediately)
            .screen()
            .overlay { if gym.exercises.isEmpty { ProgressView() } }
            .navigationTitle("Log a set")
            .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "Find an exercise")
            .autocorrectionDisabled()
            .task { await gym.loadExercises() }
        }
    }

    private func chip(_ name: String, _ value: String?) -> some View {
        Button(name) { group = value }
            .font(.spot(15, .bold, relativeTo: .subheadline))
            .foregroundStyle(group == value ? Theme.onLime : Theme.text)
            .padding(.horizontal, 15).frame(minHeight: 40)
            .background(group == value ? Theme.lime : Theme.card, in: .capsule)
            .buttonStyle(.plain)
            .accessibilityAddTraits(group == value ? .isSelected : [])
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
            Spacer(minLength: 0)
        }
        .contentShape(.rect)
    }
}
