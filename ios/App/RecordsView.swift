import SwiftUI

/// Your personal records: the most you could lift once on each lift, worked out from your best set.
struct RecordsView: View {
    @Environment(Gym.self) private var gym
    @Environment(Social.self) private var social
    var username: String
    @State private var records: [Profile.Record]? = Shelf.read("records")
    @State private var problem: String?
    @State private var group: String?

    private var groups: [String] {
        var seen = Set<String>()
        return (records ?? []).map(\.group).filter { seen.insert($0).inserted }
    }

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 12) {
                if let records {
                    if let best = records.max(by: { $0.max < $1.max }) {
                        Text("The most you could lift once, worked out from your best set. Tap a lift for its story.").font(.spot(16)).foregroundStyle(Theme.quiet)
                        strongest(best)
                        if groups.count > 1 {
                            ScrollView(.horizontal) {
                                HStack(spacing: 8) {
                                    Chip(name: "All \(records.count)", on: group == nil) { group = nil }
                                    ForEach(groups, id: \.self) { name in Chip(name: name, on: group == name) { group = name } }
                                }
                            }
                            .scrollIndicators(.hidden).scrollClipDisabled()
                        }
                        ForEach(records.filter { group == nil || $0.group == group }) { RecordRow(record: $0) }
                    } else {
                        Card { Text("Log your first set and your best on every lift shows up here.").font(.spot(17)).foregroundStyle(Theme.quiet).frame(maxWidth: .infinity, alignment: .leading) }
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .refreshable { await load() }
        .screen()
        .navigationTitle("Records").navigationBarTitleDisplayMode(.inline)
        .task(id: gym.edits) { await load() }
    }

    private func strongest(_ record: Profile.Record) -> some View {
        HStack(spacing: 15) {
            LiftPicture(path: record.picture, size: 92)
            VStack(alignment: .leading, spacing: 2) {
                Text("Your strongest lift").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
                Text(record.name).font(.spot(20, .black, relativeTo: .title3)).foregroundStyle(Theme.text)
                Text(record.max.estimate).font(.spot(33, .black, relativeTo: .title)).foregroundStyle(Theme.text) + Text(" kg").font(.spot(16, .bold)).foregroundStyle(Theme.quiet)
                Text("\(setText(record.best.weight, record.best.reps)), \(Day.inWords(record.day))").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            Spacer(minLength: 0)
        }
        .padding(15).background(Theme.card, in: .rect(cornerRadius: 24))
        .overlay { RoundedRectangle(cornerRadius: 24).strokeBorder(Theme.lime.opacity(0.45), lineWidth: 1) }
        .accessibilityElement(children: .combine)
    }

    private func load() async {
        problem = nil
        do {
            let fresh = try await social.api.profile(username).records
            records = fresh
            Shelf.write("records", fresh)
        } catch {
            if records == nil { problem = error.localizedDescription } else { gym.meet(error) }
        }
    }
}
