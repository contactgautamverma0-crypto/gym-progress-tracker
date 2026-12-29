import SwiftUI

/// What people like you usually lift, and where you are now.
struct AveragesView: View {
    @Environment(Gym.self) private var gym
    @State private var found: Averages? = Shelf.read("averages")
    @State private var problem: String?
    @State private var explaining = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                if let found {
                    usual(found)
                    SectionTitle(words: "People on Spot Me Bro").padding(.top, 18)
                    Text("How your best estimated max for each lift compares with other people who log the same lift. You're never counted in an average, and each one needs at least \(found.least) people, so nobody's numbers can be picked out.")
                        .font(.spot(16)).foregroundStyle(Theme.quiet)
                    if found.lifts.isEmpty {
                        Card {
                            Text("Nothing to compare yet. Once at least \(found.least) other people log the same lifts as you, their averages show up here, next to your best.")
                                .font(.spot(17)).foregroundStyle(Theme.quiet)
                        }
                    } else {
                        HStack(spacing: 16) {
                            HStack(spacing: 7) { Capsule().fill(Theme.quiet.opacity(0.55)).frame(width: 20, height: 9); Text("Their average best") }
                            HStack(spacing: 7) { Capsule().fill(Theme.lime).frame(width: 4, height: 15); Text("You") }
                        }
                        .font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).accessibilityHidden(true)
                        ForEach(found.lifts) { lift($0) }
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .refreshable { await load() }
        .screen()
        .navigationTitle("Averages").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    @ViewBuilder private func usual(_ found: Averages) -> some View {
        SectionTitle(words: "For your size and time lifting")
        if !found.usual.isEmpty {
            Text("For \(found.time ?? "your time") of lifting at \((found.bodyweight ?? 0).plain) kg. One rep, against your best estimated max.").font(.spot(16)).foregroundStyle(Theme.quiet)
            ForEach(found.usual) { row in Card { UsualLift(row: row) } }
            Card(padding: 15) {
                DisclosureGroup("Where these come from", isExpanded: $explaining) {
                    VStack(alignment: .leading, spacing: 9) {
                        Text("The range is from a [2021 paper](https://www.researchgate.net/publication/349287497_Classification_and_Determination_Model_of_Resistance_Training_Status) that sorts lifters by time training and by how much they lift for their bodyweight. It's a guide by the researchers, not a survey, and it only covers these three lifts.")
                        Text("The powerlifters are the middle result of people your sex, age group and bodyweight, from 290,000 lifters in [OpenPowerlifting](https://www.openpowerlifting.org). They train for these lifts, so it's normal to be below them.")
                        Text("Nobody publishes numbers like these by height, so your height is only used so that extra weight doesn't push your range up unfairly.")
                    }
                    .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).padding(.top, 8)
                }
                .font(.spot(16, .bold)).foregroundStyle(Theme.text).tint(Theme.lime)
            }
        } else if found.underAge {
            Card {
                Label("These numbers are for adults, so they show up once you're 18. For now, good form and steady progress matter more than the weight.", systemImage: "lightbulb.fill")
                    .font(.spot(17)).foregroundStyle(Theme.text)
            }
        } else {
            Card {
                VStack(alignment: .leading, spacing: 13) {
                    Text("Add your \(found.missing.formatted(.list(type: .and).locale(Locale(identifier: "en_AU")))) to see what people like you usually squat, bench press and deadlift.").font(.spot(17)).foregroundStyle(Theme.text)
                    NavigationLink("Add your details") { DetailsView { _ in Task { await load() } } }.buttonStyle(BigButton())
                }
            }
        }
    }

    private func lift(_ row: Averages.Row) -> some View {
        let asked: [(String, Averages.Group?)] = [("Weight class", row.weight), ("Height class", row.height), ("Time lifting", row.time), ("Everyone", row.everyone)]
        let groups: [(name: String, group: Averages.Group)] = asked.compactMap { name, group in group.map { (name: name, group: $0) } }
        let most = groups.reduce(row.mine) { max($0, $1.group.value) } * 1.12
        return Card {
            VStack(alignment: .leading, spacing: 13) {
                HStack(alignment: .firstTextBaseline) {
                    Text(row.name).font(.spot(18, .black)).foregroundStyle(Theme.text)
                    Spacer()
                    Text("You \(row.mine.estimate) kg").font(.spot(16, .bold)).foregroundStyle(Theme.lime)
                }
                ForEach(groups, id: \.name) { name, group in
                    VStack(alignment: .leading, spacing: 6) {
                        HStack {
                            Text(name).font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                            Text(group.people == 1 ? "1 person" : "\(group.people) people").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                            Spacer()
                            Text("\(group.value.estimate) kg").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                        }
                        GeometryReader { space in
                            let width = Double(space.size.width)
                            Capsule().fill(Theme.raised)
                            Capsule().fill(Theme.quiet.opacity(0.55)).frame(width: width * group.value / most)
                            Capsule().fill(Theme.lime).frame(width: 4, height: 18).offset(x: width * row.mine / most - 2, y: -4)
                        }
                        .frame(height: 10)
                        Text(difference(row.mine - group.value)).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                    }
                    .accessibilityElement(children: .combine)
                }
            }
        }
    }

    private func difference(_ gap: Double) -> String {
        if abs(gap) < 0.05 { return "Level with you" }
        return gap > 0 ? "You're \(gap.estimate) kg above" : "You're \((-gap).estimate) kg below"
    }

    private func load() async {
        problem = nil
        do {
            let fresh = try await gym.api.averages()
            found = fresh
            Shelf.write("averages", fresh)
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// One lift's usual range for people like you, with where you are and where competitors are.
struct UsualLift: View {
    var row: Usual

    var body: some View {
        let most = max(row.low, row.high ?? 0, row.competitors ?? 0, row.mine ?? 0) * 1.1
        VStack(alignment: .leading, spacing: 11) {
            HStack(alignment: .firstTextBaseline) {
                Text(row.name).font(.spot(18, .black)).foregroundStyle(Theme.text)
                Spacer()
                Text(range).font(.spot(21, .black, relativeTo: .title3)).foregroundStyle(Theme.lime)
                Text("kg").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            GeometryReader { space in
                let width = Double(space.size.width), from = width * row.low / most, to = width * (row.high ?? most) / most
                Capsule().fill(Theme.raised)
                Capsule().fill(LinearGradient(colors: [Theme.lime.opacity(0.55), Theme.lime.opacity(row.high == nil ? 0.12 : 0.55)], startPoint: .leading, endPoint: .trailing))
                    .frame(width: max(14, to - from)).offset(x: from)
                if let competitors = row.competitors {
                    Circle().fill(Theme.card).overlay { Circle().strokeBorder(Theme.carbs, lineWidth: 2) }.frame(width: 11, height: 11)
                        .offset(x: width * competitors / most - 5.5, y: 1.5)
                }
                if let mine = row.mine {
                    Capsule().fill(Theme.text).frame(width: 5, height: 24).padding(3).background(Theme.card, in: .capsule)
                        .offset(x: width * mine / most - 5.5, y: -8)
                }
            }
            .frame(height: 14).padding(.vertical, 4).accessibilityHidden(true)
            Text(words).font(.spot(16)).foregroundStyle(Theme.text)
            if let competitors = row.competitors {
                HStack(spacing: 7) {
                    Circle().strokeBorder(Theme.carbs, lineWidth: 2).frame(width: 11, height: 11).accessibilityHidden(true)
                    Text("Powerlifters who compete at your size: about \(competitors.whole) kg").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                }
            }
        }
        .accessibilityElement(children: .combine)
    }

    private var range: String {
        guard let high = row.high else { return "\(row.low.whole)+" }
        return row.low.rounded() == 0 ? "Up to \(high.whole)" : "\(row.low.whole)–\(high.whole)"
    }

    private var words: String {
        guard let mine = row.mine, let gap = row.gap else { return "Log one to see where you are." }
        if gap <= -0.5 { return "You: \(mine.estimate) kg. \((-gap).estimate) kg to go to get there." }
        if gap >= 0.5 { return "You: \(mine.estimate) kg. \(gap.estimate) kg above it. Strong!" }
        return "You: \(mine.estimate) kg. Right where you should be."
    }
}
