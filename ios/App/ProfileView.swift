import Charts
import SwiftUI

/// A friend's profile: who they are, then tabs for their posts, records and badges, and you against them.
/// Or your own profile, the way your friends see it.
struct ProfileView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    var username: String
    @State private var found: Profile?
    @State private var problem: String?
    @State private var watching = false
    @State private var sharing = false
    @State private var picked: Tab?

    private enum Tab: String { case posts = "Posts", records = "Records", badges = "Badges", compare = "Compare" }

    var body: some View {
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 12) {
                if let found {
                    header(found)
                    let choices = tabs(found), tab = picked.flatMap { choices.contains($0) ? $0 : nil } ?? choices.first
                    if choices.count > 1 { tabBar(choices, tab) }
                    switch tab {
                    case .posts: posts(found)
                    case .records: records(found)
                    case .badges: badges(found)
                    case .compare: if let versus = found.versus { compared(found, versus) }
                    case nil: EmptyView()
                    }
                    if let versus = found.versus, !versus.score.started {
                        Card { Text("\(found.person.username) hasn't logged any workouts yet. You'll see their lifts here once they do.").font(.spot(17)).foregroundStyle(Theme.quiet) }
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .refreshable { await load() }
        .screen()
        .navigationTitle(found?.you == true ? "Your profile" : username).navigationBarTitleDisplayMode(.inline)
        .task { await load() }
        .fullScreenCover(isPresented: $watching) { StoriesView(username: username) }
    }

    private func tabs(_ found: Profile) -> [Tab] {
        var all: [Tab] = []
        if found.posts.contains(where: { !social.gone($0) }) { all.append(.posts) }
        if !found.records.isEmpty { all.append(.records) }
        if found.versus?.score.started ?? true { all.append(.badges) }
        if found.versus?.score.started == true { all.append(.compare) }
        return all
    }

    private func tabBar(_ tabs: [Tab], _ on: Tab?) -> some View {
        HStack(spacing: 2) {
            ForEach(tabs, id: \.self) { tab in
                Button { picked = tab } label: {
                    Text(tab.rawValue).font(.spot(16, .bold)).foregroundStyle(tab == on ? Theme.onLime : Theme.quiet).lineLimit(1).minimumScaleFactor(0.6)
                        .frame(maxWidth: .infinity, minHeight: 44).background(tab == on ? Theme.lime : .clear, in: .rect(cornerRadius: 14)).contentShape(.rect)
                }
                .buttonStyle(.plain).accessibilityAddTraits(tab == on ? .isSelected : []).accessibilityIdentifier("profile-\(tab.rawValue.lowercased())")
            }
        }
        .padding(4).background(Theme.card, in: .rect(cornerRadius: 18))
    }

    private func header(_ found: Profile) -> some View {
        VStack(spacing: 0) {
            ZStack {
                if let banner = found.banner {
                    Picture(path: banner, size: 440) { Theme.raised }
                } else {
                    Image("Plates").resizable().scaledToFill()
                }
            }
            .frame(maxWidth: .infinity).frame(height: 168).clipped()
            .overlay { LinearGradient(colors: [.clear, Theme.card], startPoint: UnitPoint(x: 0.5, y: 0.45), endPoint: .bottom) }
            .allowsHitTesting(false).accessibilityHidden(true)
            Group {
                if found.story {
                    Button { watching = true } label: { face(found, seen: found.storySeen && !found.you) }
                        .buttonStyle(.plain).accessibilityLabel(found.you ? "See your story" : "See \(found.person.username)'s story")
                } else {
                    face(found, seen: false)
                }
            }
            .padding(.top, -76)
            Text(found.person.username).font(.spot(31, .black, relativeTo: .title)).tracking(-1).foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.6).padding(.top, 11)
            Text(since(found)).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).multilineTextAlignment(.center)
            HStack(spacing: 0) {
                if let workouts = found.workoutCount {
                    count(workouts, workouts == 1 ? "Workout" : "Workouts")
                    Divider().overlay(Theme.line).frame(height: 40)
                }
                if let posts = found.postCount, posts > 0 {
                    count(posts, posts == 1 ? "Post" : "Posts")
                    Divider().overlay(Theme.line).frame(height: 40)
                } else if let records = found.recordCount {
                    count(records, records == 1 ? "Record" : "Records")
                    Divider().overlay(Theme.line).frame(height: 40)
                }
                count(found.badgeCount, found.badgeCount == 1 ? "Badge" : "Badges")
            }
            .padding(.vertical, 18)
            VStack(spacing: 12) {
                if let versus = found.versus {
                    if versus.score.started { score(versus.score, found.person.username) }
                    if found.sharesBack == false, !found.person.demo {
                        Button("Share yours with \(found.person.username)") { shareBack(found) }.buttonStyle(BigButton(quiet: true)).disabled(sharing)
                    } else if found.sharesBack == true {
                        Label("You share yours with them too.", systemImage: "person.2.fill").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                    }
                } else {
                    Text("This is what the people you share with see. They never see your bodyweight, height or food.").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).multilineTextAlignment(.center)
                }
            }
            .padding(.horizontal, 18).padding(.bottom, 20)
        }
        .frame(maxWidth: .infinity).background(Theme.card).clipShape(.rect(cornerRadius: 28))
    }

    private func face(_ found: Profile, seen: Bool) -> some View {
        FaceView(person: found.person, size: 116).padding(4).overlay { Circle().stroke(seen ? Theme.line : Theme.lime, lineWidth: 3) }.background(Theme.card, in: .circle).contentShape(.circle)
    }

    private func since(_ found: Profile) -> String {
        if found.person.demo { return "Demo lifter" }
        if found.story { return found.you ? "Tap your picture to see your story" : "Tap their picture to see their story" }
        return "\(found.you ? "Training here" : "Sharing with you") since \(Day.inWords(found.since))"
    }

    private func count(_ number: Int, _ words: String) -> some View {
        VStack(spacing: 1) {
            Text(Double(number).whole).font(.spot(26, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
            Text(words).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
        .frame(maxWidth: .infinity).accessibilityElement(children: .combine)
    }

    /// Who's winning. Tap it to see why.
    private func score(_ score: Score, _ name: String) -> some View {
        Button { picked = .compare } label: {
            HStack(spacing: 10) {
                (Text("\(score.mine)").foregroundStyle(Theme.lime) + Text(" – ").foregroundStyle(Theme.quiet) + Text("\(score.theirs)").foregroundStyle(Theme.rivalText)).font(.spot(21, .black, relativeTo: .title3)).fixedSize()
                Text(score.verdict).font(.spot(16, .bold)).foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.6)
                Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
            }
            .padding(.horizontal, 18).frame(minHeight: 48).background(Theme.raised, in: .capsule).contentShape(.capsule)
        }
        .buttonStyle(.plain).accessibilityLabel("You \(score.mine), \(name) \(score.theirs). \(score.verdict)").accessibilityHint("Compares your lifts").accessibilityIdentifier("profile-score")
    }

    @ViewBuilder private func records(_ found: Profile) -> some View {
        SectionTitle(words: found.you ? "Your records" : "\(found.person.username)'s records").padding(.top, 8)
        Text("Best estimated max for each lift. Tap one to see how \(found.you ? "you" : "they") got there.").font(.spot(16)).foregroundStyle(Theme.quiet)
        ForEach(found.records) { RecordRow(record: $0) }
    }

    @ViewBuilder private func posts(_ found: Profile) -> some View {
        HStack {
            SectionTitle(words: found.you ? "Your posts" : "\(found.person.username)'s posts")
            NavigationLink { FeedView(person: found.person) } label: { Text("See all").font(.spot(16, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 44).contentShape(.rect) }.buttonStyle(.plain).fixedSize()
        }
        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 7), count: 3), spacing: 7) {
            ForEach(found.posts.filter { !social.gone($0) }) { post in NavigationLink { PostView(id: post.id, post: post) } label: { PostSquare(post: post) }.buttonStyle(.plain) }
        }
    }

    @ViewBuilder private func compared(_ found: Profile, _ versus: Versus) -> some View {
        let name = found.person.username
        Card {
            VStack(alignment: .leading, spacing: 17) {
                HStack {
                    Text("You and \(name)").font(.spot(18, .black)).foregroundStyle(Theme.text)
                    Spacer(minLength: 8)
                    BothKey(name: name)
                }
                ScoreBar(score: versus.score)
                ForEach(versus.tallies, id: \.name) { TallyRow(tally: $0, name: name) }
            }
        }
        SectionTitle(words: "Lift by lift").padding(.top, 14)
        if versus.duels.isEmpty {
            Card { Text("You don't do any of the same lifts yet. Log one of \(name)'s lifts, with the same name and equipment, to go head to head.").font(.spot(17)).foregroundStyle(Theme.quiet) }
        } else {
            Text("Best estimated max on the lifts you both do.").font(.spot(16)).foregroundStyle(Theme.quiet)
            ForEach(versus.duels) { DuelCard(duel: $0, name: name) }
            RaceChart(duels: versus.duels, name: name, first: versus.chartFirst)
        }
        if !versus.muscles.isEmpty { MuscleWeb(parts: versus.muscles, name: name, ahead: versus.ahead, behind: versus.behind) }
        Fortnight(days: versus.days, name: name)
    }

    @ViewBuilder private func badges(_ found: Profile) -> some View {
        SectionTitle(words: found.you ? "Your badges" : "\(found.person.username)'s badges").padding(.top, 8)
        Text("\(found.badgeCount) of \(found.badgeTotal) earned.\(found.versus.map { " You have \($0.myBadges)." } ?? "")").font(.spot(16)).foregroundStyle(Theme.quiet)
        LazyVGrid(columns: [GridItem(.adaptive(minimum: 98), spacing: 10)], spacing: 16) {
            ForEach(found.badges) { badge in
                VStack(spacing: 5) {
                    Medal(badge: badge, size: 78)
                    Text(badge.name).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.text).multilineTextAlignment(.center).lineLimit(2, reservesSpace: true)
                }
                .accessibilityElement(children: .combine)
            }
        }
        .padding(.top, 4)
    }

    private func load() async {
        problem = nil
        do {
            let fresh = try await social.api.profile(username)
            social.take(fresh.posts)
            found = fresh
        } catch {
            if found == nil { problem = error.localizedDescription } else { gym.meet(error) }
        }
    }

    private func shareBack(_ profile: Profile) {
        sharing = true
        Task {
            defer { sharing = false }
            do {
                _ = try await social.api.share(with: profile.person.username)
                gym.say("\(profile.person.username) can now see your progress")
                await load()
                await social.refresh()
            } catch {
                gym.meet(error)
            }
        }
    }
}

/// A small square of a post.
struct PostSquare: View {
    var post: Post

    var body: some View {
        Color.clear.aspectRatio(1, contentMode: .fit)
            .overlay {
                if let picture = post.picture {
                    Picture(path: picture, size: 200) { Theme.raised }
                } else {
                    VStack(spacing: 4) {
                        Image(systemName: "trophy.fill").font(.system(size: 17)).foregroundStyle(Theme.lime)
                        Text(post.records.first?.best ?? post.title).font(.spot(15, .black)).foregroundStyle(Theme.text)
                        Text(post.records.first?.name ?? "").font(.spot(12, relativeTo: .caption)).foregroundStyle(Theme.quiet).lineLimit(2)
                    }
                    .multilineTextAlignment(.center).minimumScaleFactor(0.7).padding(7).frame(maxWidth: .infinity, maxHeight: .infinity).background(Theme.card)
                }
            }
            .clipShape(.rect(cornerRadius: 14)).contentShape(.rect)
            .accessibilityElement().accessibilityLabel("\(post.records.first.map { "Record on \($0.name)" } ?? (post.title.isEmpty ? "Photo" : post.title)), \(post.when)")
    }
}

// MARK: Head to head

/// The score as a bar, and how it's counted.
struct ScoreBar: View {
    var score: Score

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            if score.mine + score.theirs > 0 {
                GeometryReader { space in
                    let mine = Double(score.mine) / Double(score.mine + score.theirs)
                    let gap: CGFloat = score.mine > 0 && score.theirs > 0 ? 3 : 0
                    HStack(spacing: gap) {
                        Capsule().fill(Theme.lime).frame(width: max(0, (space.size.width - gap) * CGFloat(mine)))
                        if score.theirs > 0 { Capsule().fill(Theme.rival) }
                    }
                }
                .frame(height: 10).accessibilityHidden(true)
            }
            Text("One point for each total and each lift you both do. Ties don't count.").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
    }
}

/// One total, with a bar for each of you.
struct TallyRow: View {
    var tally: Versus.Tally
    var name: String

    var body: some View {
        let most = Double(max(tally.mine, tally.theirs, 1))
        VStack(spacing: 7) {
            HStack {
                Text(Double(tally.mine).whole).foregroundStyle(tally.mine >= tally.theirs ? Theme.lime : Theme.quiet)
                Spacer()
                Text(tally.name).font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                Spacer()
                Text(Double(tally.theirs).whole).foregroundStyle(tally.theirs >= tally.mine ? Theme.rivalText : Theme.quiet)
            }
            .font(.spot(20, .black, relativeTo: .title3))
            HStack(spacing: 6) {
                Meter(share: Double(tally.mine) / most, height: 8).scaleEffect(x: -1)
                Meter(share: Double(tally.theirs) / most, colour: Theme.rival, height: 8)
            }
        }
        .accessibilityElement(children: .ignore).accessibilityLabel("\(tally.name): you \(tally.mine), \(name) \(tally.theirs)")
    }
}

/// One lift you both do.
struct DuelCard: View {
    var duel: Versus.Duel
    var name: String

    var body: some View {
        let most = max(duel.mine.max, duel.theirs.max, 1)
        Card {
            VStack(alignment: .leading, spacing: 12) {
                HStack(spacing: 11) {
                    LiftPicture(path: duel.picture, size: 44)
                    Text(duel.name).font(.spot(17, .black)).foregroundStyle(Theme.text)
                    Spacer(minLength: 4)
                    Text(duel.level ? "Dead level" : "\(duel.gap > 0 ? "You" : name) +\(abs(duel.gap).estimate) kg").font(.spot(14, .bold, relativeTo: .footnote))
                        .foregroundStyle(duel.level ? Theme.text : duel.gap > 0 ? Theme.lime : Theme.rivalText)
                        .padding(.horizontal, 10).padding(.vertical, 6).background((duel.level ? Theme.quiet : duel.gap > 0 ? Theme.lime : Theme.rival).opacity(0.17), in: .capsule).lineLimit(1).minimumScaleFactor(0.7)
                }
                bar("You", duel.mine, most, Theme.lime)
                bar(name, duel.theirs, most, Theme.rival)
                Text(tip).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private func bar(_ who: String, _ side: Versus.Duel.Side, _ most: Double, _ colour: Color) -> some View {
        VStack(alignment: .leading, spacing: 5) {
            HStack {
                Text(who).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.text).lineLimit(1)
                Text(setText(side.best.weight, side.best.reps)).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).fixedSize()
                Spacer(minLength: 4)
                Text("\(side.max.estimate) kg").font(.spot(15, .black, relativeTo: .subheadline)).foregroundStyle(Theme.text).fixedSize()
            }
            Meter(share: side.max / most, colour: colour, height: 10)
        }
    }

    private var tip: String {
        let set = duel.aim.map { setText($0.weight, $0.reps) }
        if duel.gap > 0, !duel.level { return set.map { "\(name) needs \($0) to pass you." } ?? "\(name) has a long way to go to catch you." }
        return set.map { "\($0) would put you in front." } ?? "Keep building. You need to beat \(duel.theirs.max.estimate) kg."
    }
}

struct BothKey: View {
    var name: String

    var body: some View {
        HStack(spacing: 16) {
            HStack(spacing: 7) { Circle().fill(Theme.lime).frame(width: 10, height: 10); Text("You") }
            HStack(spacing: 7) { Circle().fill(Theme.rival).frame(width: 10, height: 10); Text(name) }
        }
        .font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).accessibilityHidden(true)
    }
}

/// Both of you over time, one lift at a time.
struct RaceChart: View {
    var duels: [Versus.Duel]
    var name: String
    @State private var picked: Int

    init(duels: [Versus.Duel], name: String, first: Int) {
        self.duels = duels
        self.name = name
        _picked = State(initialValue: duels.indices.contains(first) ? first : 0)
    }

    var body: some View {
        let duel = duels[min(picked, duels.count - 1)]
        Card {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Text("Progress").font(.spot(18, .black)).foregroundStyle(Theme.text)
                    Spacer()
                    Picker("Lift", selection: $picked) { ForEach(duels.indices, id: \.self) { Text(duels[$0].name).tag($0) } }.tint(Theme.lime).labelsHidden()
                }
                Chart {
                    line(duel.theirs.line, name, Theme.rival)
                    line(duel.mine.line, "You", Theme.lime)
                }
                .chartLegend(.hidden)
                .chartXScale(range: .plotDimension(startPadding: 6, endPadding: 14))
                .chartYScale(domain: .automatic(includesZero: false))
                .chartYAxis {
                    AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) {
                        AxisGridLine().foregroundStyle(Theme.line.opacity(0.4))
                        AxisValueLabel().foregroundStyle(Theme.quiet)
                    }
                }
                .chartXAxis { AxisMarks(preset: .aligned, values: .automatic(desiredCount: 4)) { AxisValueLabel(format: .dateTime.day().month(.abbreviated)).foregroundStyle(Theme.quiet) } }
                .frame(height: 210)
                .accessibilityLabel("Your best estimated max and \(name)'s on \(duel.name) at each workout")
                BothKey(name: name)
            }
        }
    }

    @ChartContentBuilder private func line(_ spots: [Versus.Duel.Spot], _ who: String, _ colour: Color) -> some ChartContent {
        ForEach(spots, id: \.day) { spot in
            LineMark(x: .value("Day", spot.date), y: .value("Estimated max", spot.max), series: .value("Who", who))
                .foregroundStyle(colour).lineStyle(.init(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
            if spots.count == 1 { PointMark(x: .value("Day", spot.date), y: .value("Estimated max", spot.max)).foregroundStyle(colour).symbolSize(60) }
        }
    }
}

/// Sets for each body part, as a web with a shape for each of you.
struct MuscleWeb: View {
    var parts: [Versus.Tally]
    var name: String
    var ahead: Versus.Tally?
    var behind: Versus.Tally?

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                Text("Who trains what").font(.spot(18, .black)).foregroundStyle(Theme.text)
                Text("Sets for each body part in the last 4 weeks.").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                Canvas { context, size in draw(&context, size) }
                    .aspectRatio(336 / 280, contentMode: .fit).frame(maxWidth: 380).frame(maxWidth: .infinity)
                    .accessibilityElement()
                    .accessibilityLabel(parts.map { "\($0.name): you \($0.mine), \(name) \($0.theirs)" }.joined(separator: ". "))
                BothKey(name: name)
                if let words { Text(words).font(.spot(16)).foregroundStyle(Theme.text) }
            }
        }
    }

    private var words: String? {
        let theirs = behind.map { "\(name) trains more \($0.name.lowercased()), \($0.theirs) sets to your \($0.mine)." }
        let yours = ahead.map { "You're ahead on \($0.name.lowercased()), \($0.mine) to \($0.theirs)." }
        let found = [theirs, yours].compactMap { $0 }
        return found.isEmpty ? nil : found.joined(separator: " ")
    }

    private func draw(_ context: inout GraphicsContext, _ size: CGSize) {
        let scale = size.width / 336, middle = CGPoint(x: 168 * scale, y: 136 * scale), radius = 92 * scale
        let most = Double(parts.map { max($0.mine, $0.theirs) }.max() ?? 1), count = parts.count
        func spot(_ at: Int, _ share: Double) -> CGPoint {
            let angle = 2 * Double.pi * Double(at) / Double(count)
            return CGPoint(x: middle.x + radius * CGFloat(share * sin(angle)), y: middle.y - radius * CGFloat(share * cos(angle)))
        }
        func shape(_ share: (Int) -> Double) -> Path {
            var path = Path()
            path.addLines((0..<count).map { spot($0, share($0)) })
            path.closeSubpath()
            return path
        }
        let grid = GraphicsContext.Shading.color(Theme.line.opacity(0.55))
        for ring in 1...3 { context.stroke(shape { _ in Double(ring) / 3 }, with: grid, lineWidth: 1) }
        for at in 0..<count {
            var spoke = Path()
            spoke.move(to: middle)
            spoke.addLine(to: spot(at, 1))
            context.stroke(spoke, with: grid, lineWidth: 1)
        }
        for (path, colour) in [(shape { Double(parts[$0].theirs) / most }, Theme.rival), (shape { Double(parts[$0].mine) / most }, Theme.lime)] {
            context.fill(path, with: .color(colour.opacity(0.24)))
            context.stroke(path, with: .color(colour), style: StrokeStyle(lineWidth: 2.5, lineJoin: .round))
        }
        for (at, part) in parts.enumerated() {
            let place = spot(at, 1.2), side = place.x - middle.x
            let anchor: UnitPoint = abs(side) < 5 ? .center : side > 0 ? .leading : .trailing
            let above: CGFloat = abs(side) < 5 ? (place.y < middle.y ? -8 : 8) : 0
            let font = Font.custom(Face.bold.rawValue, fixedSize: 13)
            context.draw(Text(part.name).font(font).foregroundStyle(Theme.text), at: CGPoint(x: place.x, y: place.y + above - 7), anchor: anchor)
            let numbers = Text("\(part.mine)").foregroundStyle(Theme.lime) + Text(" v ").foregroundStyle(Theme.quiet) + Text("\(part.theirs)").foregroundStyle(Theme.rivalText)
            context.draw(numbers.font(font), at: CGPoint(x: place.x, y: place.y + above + 9), anchor: anchor)
        }
    }
}

/// The days each of you trained in the last two weeks.
struct Fortnight: View {
    var days: [Versus.Pair]
    var name: String

    var body: some View {
        let mine = days.filter(\.mine).count, theirs = days.filter(\.theirs).count
        Card {
            VStack(alignment: .leading, spacing: 12) {
                Text("Last 2 weeks").font(.spot(18, .black)).foregroundStyle(Theme.text)
                Text("You trained \(plural(mine, "day")) and \(name) trained \(theirs).").font(.spot(16)).foregroundStyle(Theme.quiet)
                HStack(spacing: 0) {
                    ForEach(days, id: \.day) { pair in
                        VStack(spacing: 6) {
                            Text(Day.name(Day.weekday(Day.date(pair.day))).prefix(1)).font(.spot(12, .bold, relativeTo: .caption2)).foregroundStyle(pair.day == Day.text() ? Theme.text : Theme.quiet)
                            Circle().fill(pair.mine ? Theme.lime : Theme.raised).frame(width: 14, height: 14)
                            Circle().fill(pair.theirs ? Theme.rival : Theme.raised).frame(width: 14, height: 14)
                        }
                        .frame(maxWidth: .infinity)
                    }
                }
                .accessibilityHidden(true)
                BothKey(name: name)
            }
        }
    }
}

/// A lift's best, and how they got there once you tap it.
struct RecordRow: View {
    var record: Profile.Record
    @State private var open = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button { withAnimation(.snappy) { open.toggle() } } label: {
                HStack(spacing: 13) {
                    LiftPicture(path: record.picture)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(record.name).font(.spot(17, .black)).foregroundStyle(Theme.text).multilineTextAlignment(.leading)
                        Text("\(setText(record.best.weight, record.best.reps).replacingOccurrences(of: " ", with: "\u{a0}")), \(Day.inWords(record.day))").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                    }
                    .layoutPriority(1)
                    Spacer(minLength: 4)
                    VStack(alignment: .trailing, spacing: 3) {
                        Text("\(record.max.estimate) kg").font(.spot(18, .black)).foregroundStyle(Theme.text)
                        if record.gain > 0 { Text("+\(record.gain.estimate)").font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(Theme.lime).padding(.horizontal, 8).padding(.vertical, 3).background(Theme.limeSoft, in: .capsule) }
                    }
                    .fixedSize()
                    Image(systemName: "chevron.down").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet).rotationEffect(.degrees(open ? 180 : 0))
                }
                .padding(13).contentShape(.rect)
            }
            .buttonStyle(.plain)
            if open { story.padding(.horizontal, 15).padding(.bottom, 15) }
        }
        .background(Theme.card, in: .rect(cornerRadius: 22))
    }

    private var story: some View {
        VStack(alignment: .leading, spacing: 9) {
            if record.history.count > 1 {
                Chart(record.history, id: \.day) { entry in
                    LineMark(x: .value("Day", Day.date(entry.day)), y: .value("Estimated max", entry.max)).foregroundStyle(Theme.lime).lineStyle(.init(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
                    PointMark(x: .value("Day", Day.date(entry.day)), y: .value("Estimated max", entry.max)).foregroundStyle(Theme.lime).symbolSize(34)
                }
                .chartYScale(domain: .automatic(includesZero: false))
                .chartYAxis { AxisMarks(position: .leading, values: .automatic(desiredCount: 3)) { AxisGridLine().foregroundStyle(Theme.line.opacity(0.4)); AxisValueLabel().foregroundStyle(Theme.quiet) } }
                .chartXAxis { AxisMarks(preset: .aligned, values: .automatic(desiredCount: 3)) { AxisValueLabel(format: .dateTime.day().month(.abbreviated)).foregroundStyle(Theme.quiet) } }
                .frame(height: 140).accessibilityHidden(true)
            }
            ForEach(record.history.prefix(6), id: \.day) { entry in
                HStack {
                    Text(setText(entry.weight, entry.reps)).font(.spot(16, .bold)).foregroundStyle(Theme.text)
                    Spacer()
                    Text(Day.words(entry.day)).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                }
                .accessibilityElement(children: .combine)
            }
        }
    }
}
