import SwiftUI

/// Every medal: the ones you've earned, the ones you're closest to, then all of them by group.
struct BadgesView: View {
    @Environment(Gym.self) private var gym
    @State private var list: BadgeList? = Shelf.read("badges")
    @State private var problem: String?

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 10) {
                if let list {
                    summary(list)
                    if let latest = list.latest { newest(latest) }
                    let all = Dictionary(uniqueKeysWithValues: list.all.map { ($0.id, $0) })
                    let next = list.next.compactMap { all[$0] }
                    if !next.isEmpty {
                        SectionTitle(words: "Closest to unlocking").padding(.top, 16)
                        // Their own ids, because the same badges are further down too.
                        ForEach(Array(next.enumerated()), id: \.offset) { BadgeRow(badge: $1) }
                    }
                    ForEach(list.groups) { group in
                        HStack(alignment: .firstTextBaseline) {
                            SectionTitle(words: group.name)
                            Text("\(group.earned) of \(group.badges.count)").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).fixedSize()
                        }
                        .padding(.top, 20)
                        Text(group.about).font(.spot(16)).foregroundStyle(Theme.quiet)
                        if group.badges.contains(where: \.needsBodyweight) {
                            NavigationLink { DetailsView { _ in Task { await load() } } } label: {
                                Label("Add your bodyweight to unlock these. Only you ever see it.", systemImage: "scalemass.fill")
                                    .font(.spot(16, .bold)).foregroundStyle(Theme.lime).multilineTextAlignment(.leading)
                                    .padding(15).frame(maxWidth: .infinity, alignment: .leading).background(Theme.limeSoft, in: .rect(cornerRadius: 18))
                            }
                            .buttonStyle(.plain)
                        }
                        ForEach(group.badges) { BadgeRow(badge: $0) }
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .refreshable { await load() }
        .screen()
        .navigationTitle("Badges").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func summary(_ list: BadgeList) -> some View {
        Card(padding: 18) {
            VStack(alignment: .leading, spacing: 13) {
                HStack(alignment: .firstTextBaseline, spacing: 9) {
                    Text("\(list.earned)").font(.spot(48, .black, relativeTo: .largeTitle)).tracking(-1.5).foregroundStyle(Theme.text)
                    Text("of \(list.total) earned").font(.spot(18)).foregroundStyle(Theme.quiet)
                }
                Meter(share: Double(list.earned) / Double(max(1, list.total)), height: 9)
                Flow(spacing: 14) {
                    ForEach(Medal.tiers, id: \.tier) { each in
                        let mine = list.all.filter { $0.tier == each.tier }
                        HStack(spacing: 7) {
                            Circle().fill(each.colour).frame(width: 13, height: 13)
                            Text("\(each.name) \(mine.filter { $0.earned != nil }.count)/\(mine.count)").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                        }
                    }
                }
            }
        }
    }

    private func newest(_ badge: Badge) -> some View {
        Card(padding: 18) {
            HStack(spacing: 18) {
                Medal(badge: badge, size: 108)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Latest badge").font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                    Text(badge.name).font(.spot(22, .black, relativeTo: .title3)).foregroundStyle(Theme.text)
                    Text("\(badge.requirement) Earned \(Day.inWords(badge.earned ?? "")).").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                }
            }
            .accessibilityElement(children: .combine)
        }
    }

    private func load() async {
        problem = nil
        do {
            let fresh = try await gym.api.badges()
            list = fresh
            Shelf.write("badges", fresh)
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// A badge with what it's for, and when you earned it or how far off it is.
struct BadgeRow: View {
    var badge: Badge

    var body: some View {
        let earned = badge.earned != nil
        HStack(spacing: 15) {
            Medal(badge: badge)
            VStack(alignment: .leading, spacing: 4) {
                Text(badge.name).font(.spot(17, .black)).foregroundStyle(earned ? Theme.text : Theme.quiet)
                Text(badge.requirement).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                if let day = badge.earned {
                    Label("Earned \(Day.inWords(day))", systemImage: "checkmark").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.good)
                } else {
                    if badge.percent > 0 { Meter(share: badge.percent / 100, colour: Theme.quiet).padding(.vertical, 2) }
                    if !badge.note.isEmpty { Text(badge.note).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet) }
                }
            }
            Spacer(minLength: 0)
        }
        .padding(14)
        .background(earned ? Theme.card : Theme.card.opacity(0.35), in: .rect(cornerRadius: 22))
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(badge.name). \(badge.requirement) \(badge.earned.map { "Earned \(Day.inWords($0))" } ?? "Not earned yet. \(badge.note)")")
    }
}

/// Your streak, its milestones, and the last few months.
struct StreakView: View {
    @Environment(Gym.self) private var gym
    @State private var streak: StreakDetail? = Shelf.read("streak")
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                if let streak {
                    hero(streak)
                    Card {
                        VStack(spacing: 16) {
                            HStack {
                                Stat(value: "\(streak.days)", label: streak.days == 1 ? "day now" : "days now")
                                Stat(value: "\(streak.best)", label: "best streak")
                            }
                            HStack {
                                Stat(value: "\(streak.weeks)", label: streak.weeks == 1 ? "week in a row" : "weeks in a row")
                                Stat(value: "\(streak.workouts)", label: streak.workouts == 1 ? "day trained" : "days trained")
                            }
                        }
                    }
                    SectionTitle(words: "The last \(streak.calendar.count) weeks").padding(.top, 14)
                    Card { StreakCalendar(weeks: streak.calendar) }
                    SectionTitle(words: "Milestones").padding(.top, 14)
                    LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 9), count: 4), spacing: 9) {
                        ForEach(streak.milestones, id: \.self) { milestone($0, streak) }
                    }
                    Text("Reached milestones stay ticked, even after a streak ends. Four of them earn a badge:").font(.spot(16)).foregroundStyle(Theme.quiet).padding(.top, 4)
                    ForEach(streak.badges) { BadgeRow(badge: $0) }
                    SectionTitle(words: "How streaks work").padding(.top, 14)
                    VStack(alignment: .leading, spacing: 10) {
                        rule("Any workout counts, even one set.")
                        rule("You can rest up to \(streak.restDays) days in a row. Rest one more and the streak ends.")
                        rule("Your streak counts every day from its first workout to its latest, rest days included.")
                        rule("Forgot to log a workout? Log it with the right date and it fills the gap.")
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .refreshable { await load() }
        .screen()
        .navigationTitle("Streak").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func hero(_ streak: StreakDetail) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Image(systemName: "flame.fill").font(.system(size: 64))
                .foregroundStyle(streak.days > 0 ? AnyShapeStyle(LinearGradient(colors: [Theme.flame, Color(0xFFC54A)], startPoint: .top, endPoint: .bottom)) : AnyShapeStyle(Theme.line))
                .padding(.bottom, 6).accessibilityHidden(true)
            if streak.days > 0 {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text("\(streak.days)").font(.spot(66, .black, relativeTo: .largeTitle)).tracking(-2.5).foregroundStyle(Theme.text)
                    Text(streak.days == 1 ? "day" : "days").font(.spot(25, .black, relativeTo: .title2)).foregroundStyle(Theme.quiet)
                }
                .accessibilityElement(children: .combine)
            } else {
                Text(streak.headline).font(.spot(32, .black, relativeTo: .largeTitle)).tracking(-0.8).foregroundStyle(Theme.text)
            }
            Text(streak.message).font(.spot(18, .bold)).foregroundStyle(Theme.text)
            if let since = streak.since {
                Text("Started \(Day.inWords(since)).\(streak.days > 1 && streak.days == streak.best ? " Your longest yet." : "")").font(.spot(16)).foregroundStyle(Theme.quiet)
            }
        }
        .padding(22).frame(maxWidth: .infinity, alignment: .leading)
        .background {
            ZStack {
                Theme.card
                if streak.days > 0 { RadialGradient(colors: [Theme.flame.opacity(0.32), .clear], center: UnitPoint(x: 0.2, y: 0.45), startRadius: 0, endRadius: 260) }
            }
        }
        .clipShape(.rect(cornerRadius: 28))
        .overlay { if streak.days > 0 { RoundedRectangle(cornerRadius: 28).strokeBorder(Theme.flame.opacity(0.45), lineWidth: 1) } }
    }

    private func milestone(_ target: Int, _ streak: StreakDetail) -> some View {
        let done = streak.best >= target, next = target == streak.next
        return VStack(spacing: 3) {
            Image(systemName: done ? "checkmark.circle.fill" : "flame.fill").font(.system(size: 24, weight: .bold)).foregroundStyle(done ? Theme.flame : Theme.line)
            Text("\(target)").font(.spot(22, .black, relativeTo: .title3)).foregroundStyle(done || next ? Theme.text : Theme.quiet)
            Text(next ? "\(target - streak.days) to go" : "days").font(.spot(13, next ? .bold : .regular, relativeTo: .caption)).foregroundStyle(next ? Theme.lime : Theme.quiet)
        }
        .minimumScaleFactor(0.7).lineLimit(1)
        .padding(.vertical, 12).frame(maxWidth: .infinity)
        .background(Theme.card, in: .rect(cornerRadius: 18))
        .overlay { if next { RoundedRectangle(cornerRadius: 18).strokeBorder(Theme.lime, lineWidth: 1.5) } }
        .accessibilityElement(children: .combine)
        .accessibilityLabel(done ? "\(target) days, reached" : next ? "\(target) days, \(target - streak.days) to go" : "\(target) days")
    }

    private func rule(_ words: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 11) {
            Circle().fill(Theme.flame).frame(width: 6, height: 6).alignmentGuide(.firstTextBaseline) { $0[.bottom] + 3 }
            Text(words).font(.spot(17)).foregroundStyle(Theme.text)
        }
    }

    private func load() async {
        problem = nil
        do {
            let fresh = try await gym.api.streak()
            streak = fresh
            Shelf.write("streak", fresh)
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// A square for each day, one column a week, Monday at the top.
struct StreakCalendar: View {
    var weeks: [[StreakDetail.Cell]]

    /// As tall as seven squares, when all the weeks fill the width.
    private struct Squares: Layout {
        static let names: CGFloat = 30, months: CGFloat = 18, gap: CGFloat = 3
        var weeks: Int

        static func side(_ width: CGFloat, _ weeks: Int) -> CGFloat { max(4, (width - names + gap) / CGFloat(max(1, weeks)) - gap) }

        func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
            let width = proposal.width ?? 320
            return CGSize(width: width, height: Self.months + Self.side(width, weeks) * 7 + Self.gap * 6)
        }

        func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
            for view in subviews { view.place(at: bounds.origin, proposal: ProposedViewSize(bounds.size)) }
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 13) {
            Squares(weeks: weeks.count) {
                Canvas { context, size in
                    let side = Squares.side(size.width, weeks.count), step = side + Squares.gap, today = Day.text()
                    func write(_ words: String, _ x: CGFloat, _ y: CGFloat) {
                        context.draw(Text(words).font(.custom(Face.regular.rawValue, fixedSize: 11)).foregroundStyle(Theme.quiet), at: CGPoint(x: x, y: y), anchor: .leading)
                    }
                    for row in [0, 2, 4, 6] { write(String(Day.name(row).prefix(3)), 0, Squares.months + CGFloat(row) * step + side / 2) }
                    for (at, week) in weeks.enumerated() {
                        let x = Squares.names + CGFloat(at) * step
                        if let month = month(at) { write(month, x, 6) }
                        for (row, cell) in week.enumerated() {
                            let box = CGRect(x: x, y: Squares.months + CGFloat(row) * step, width: side, height: side)
                            if cell.kind == "future" {
                                context.stroke(Path(roundedRect: box.insetBy(dx: 0.5, dy: 0.5), cornerRadius: side * 0.22), with: .color(Theme.raised), lineWidth: 1)
                            } else {
                                context.fill(Path(roundedRect: box, cornerRadius: side * 0.22), with: .color(colour(cell.kind)))
                            }
                            if cell.day == today {
                                context.stroke(Path(roundedRect: box.insetBy(dx: -1, dy: -1), cornerRadius: side * 0.26), with: .color(Theme.text), lineWidth: 1.6)
                            }
                        }
                    }
                }
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("\(plural(weeks.joined().filter { $0.kind == "trained" }.count, "day")) with a workout in the last \(weeks.count) weeks")
            Flow(spacing: 14) {
                legend("Workout", "trained")
                legend("Rest day in a streak", "rest")
                legend("No streak", "off")
            }
        }
    }

    /// A month's name over the first week that starts in it, unless the next name would run into it.
    private func month(_ at: Int) -> String? {
        func number(_ week: Int) -> Int { weeks.indices.contains(week) ? Int(weeks[week].first?.day.suffix(2) ?? "") ?? 9 : 9 }
        guard let first = weeks[at].first, number(at) <= 7 || (at == 0 && number(1) > 7) else { return nil }
        return Day.date(first.day).formatted(.dateTime.month(.abbreviated))
    }

    private func colour(_ kind: String) -> Color {
        switch kind {
        case "trained": Theme.flame
        case "rest": Theme.flame.opacity(0.26)
        case "future": .clear
        default: Theme.raised
        }
    }

    private func legend(_ words: String, _ kind: String) -> some View {
        HStack(spacing: 7) {
            RoundedRectangle(cornerRadius: 3.5).fill(colour(kind)).frame(width: 13, height: 13)
            Text(words).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
    }
}
