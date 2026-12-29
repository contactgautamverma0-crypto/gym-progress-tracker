import SwiftUI

struct TodayView: View {
    @Environment(Gym.self) private var gym
    @Environment(Route.self) private var route
    @Environment(Social.self) private var social
    @Environment(\.log) private var log
    @State private var finishing = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    if let home = gym.home {
                        if let feed = social.home {
                            if feed.state == "on", !(feed.friends.isEmpty && feed.stories.isEmpty) { StoryRow(home: feed) { route.open(PhotoStart(shape: "story")) }.modifier(Sideways()) }
                            if feed.state == "ask", !feed.friends.isEmpty { FeedInvite(home: feed) }
                        }
                        RecordOffer()
                        NavigationLink { StreakView() } label: { StreakCard(streak: home.streak) }.buttonStyle(.plain).accessibilityIdentifier("streak")
                        if home.plan == nil, gym.weekday == nil, let next = home.nextUp {
                            NextUpCard(next: next)
                            if home.week.isEmpty {
                                NavigationLink { PlanView() } label: { RowLabel(name: "Plan your week", icon: "calendar") }
                                    .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20))
                            }
                        } else {
                            plan(home)
                        }
                        if !home.today.isEmpty { finish }
                        others(home)
                        if home.workouts.isEmpty, home.today.isEmpty { start }
                        if let feed = social.home {
                            FromFriends(home: feed)
                            RivalsCard(home: feed)
                        }
                        if let food = home.food { Button { route.tab = .food } label: { FoodCard(food: food) }.buttonStyle(.plain).accessibilityIdentifier("food-card") }
                        if let muscles = home.muscles, !home.workouts.isEmpty { MusclesCard(muscles: muscles) }
                        tiles(home)
                        if let usual = home.usual, !home.workouts.isEmpty { UsualCard(usual: usual, bodyweight: home.user.bodyweight) }
                        recent(home)
                        if home.sample == true { SampleCard() }
                    } else if gym.loading {
                        ProgressView().padding(.top, 120)
                    } else {
                        ContentUnavailableView {
                            Label("Can't load your workouts", systemImage: "wifi.slash")
                        } actions: {
                            Button("Try again") { Task { await gym.refresh() } }
                        }
                    }
                }
                .padding(.horizontal, 16).padding(.bottom, 24).column()
            }
            .refreshable {
                await gym.refresh()
                await social.refresh()
            }
            .screen()
            .modifier(SwipeToPhoto())
            .navigationTitle(title)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    Image("Word").resizable().scaledToFit().frame(height: 21).accessibilityLabel("Spot Me Bro")
                }
                ToolbarItem(placement: .topBarLeading) {
                    Button { route.open(PhotoStart()) } label: { Image(systemName: "plus.app") }.accessibilityLabel("Make a photo").accessibilityIdentifier("make-photo")
                }
                ToolbarItemGroup(placement: .topBarTrailing) {
                    if !gym.outbox.isEmpty {
                        Label("\(gym.outbox.count) to send", systemImage: "arrow.up.circle").font(.spot(14, .bold)).foregroundStyle(Theme.quiet)
                    }
                    NavigationLink { PlanView() } label: { Image(systemName: "calendar") }.accessibilityLabel("Weekly plan")
                }
            }
            .sheet(isPresented: $finishing) { FinishView() }
        }
    }

    private var title: String { gym.weekday.map(Day.name) ?? "Today" }

    @ViewBuilder private func plan(_ home: Home) -> some View {
        if let plan = home.plan {
            VStack(alignment: .leading, spacing: 0) {
                VStack(alignment: .leading, spacing: 6) {
                    Text("\(plan.done) of \(plan.total) done")
                        .font(.spot(14, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
                        .padding(.horizontal, 11).padding(.vertical, 5)
                        .background(Theme.background.opacity(0.7), in: .capsule)
                    Spacer(minLength: 34)
                    Text(plan.title).font(.spot(30, .black, relativeTo: .title)).tracking(-0.8).foregroundStyle(Theme.text)
                }
                .padding(18)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background {
                    Image("Plates").resizable().scaledToFill()
                        .overlay(LinearGradient(colors: [Theme.card.opacity(0.35), Theme.card], startPoint: .top, endPoint: .bottom))
                        .accessibilityHidden(true)
                }
                .clipped()
                ForEach(plan.exercises) { item in
                    Button { log(item.exercise) } label: { PlanRow(item: item) }
                        .buttonStyle(.plain)
                        .accessibilityIdentifier("plan-\(item.name)")
                }
                ForEach(plan.cardio) { item in
                    NavigationLink { CardioForm(key: item.kind, name: item.name) } label: {
                        HStack(spacing: 13) {
                            Image(systemName: "figure.run").font(.system(size: 22, weight: .bold)).foregroundStyle(Theme.lime)
                                .frame(width: 56, height: 56).background(Theme.raised, in: .rect(cornerRadius: 14))
                            VStack(alignment: .leading, spacing: 2) {
                                Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                Text(item.done ? "Done" : "Tap to log it").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                            }
                            Spacer()
                            Image(systemName: item.done ? "checkmark.circle.fill" : "chevron.right").font(.system(size: item.done ? 18 : 14, weight: .bold)).foregroundStyle(item.done ? Theme.lime : Theme.quiet)
                        }
                        .padding(.horizontal, 14).padding(.vertical, 9).contentShape(.rect)
                    }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("cardio-\(item.kind)")
                }
            }
            .padding(.bottom, 6)
            .background(Theme.card)
            .clipShape(.rect(cornerRadius: 24))
        } else {
            Card {
                VStack(alignment: .leading, spacing: 8) {
                    Text(home.week.isEmpty ? "No plan yet" : "Rest day").font(.spot(26, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
                    Text(home.week.isEmpty
                        ? "Set up your week and each day's workout shows up here. Or tap Log to train without one."
                        : "Nothing planned. Pick another day below, or tap Log to train anyway.")
                        .font(.spot(16)).foregroundStyle(Theme.quiet)
                    if home.week.isEmpty {
                        NavigationLink("Plan my week") { PlanView() }.buttonStyle(BigButton()).padding(.top, 6)
                    }
                }
            }
        }
    }

    /// Nothing logged yet.
    private var start: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                Text("Start with your first set").font(.spot(24, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
                Text("Log what you lifted and this page fills up with your progress: records, streaks and what to lift next.").font(.spot(16)).foregroundStyle(Theme.quiet)
                Button("Log a set") { route.tab = .log }.buttonStyle(BigButton()).padding(.top, 6)
                Button("Add sample workouts") { Task { await sample() } }.buttonStyle(BigButton(quiet: true))
                Text("Sample workouts are ten weeks of example training, so you can look around. You can remove them at any time.").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            }
        }
    }

    private func sample() async {
        do { try await gym.api.addSample() } catch { gym.meet(error) }
        await gym.changedLog()
    }

    @ViewBuilder private func tiles(_ home: Home) -> some View {
        if home.record != nil || home.volume != nil, !home.workouts.isEmpty {
            HStack(spacing: 12) {
                if let record = home.record {
                    NavigationLink { LiftView(id: record.id, name: record.name) } label: {
                        Tile(name: "Latest record", icon: "trophy.fill") {
                            Text(record.weight.plain).font(.spot(29, .black, relativeTo: .title)) + Text(" kg × \(record.reps)").font(.spot(15, .bold)).foregroundStyle(Theme.quiet)
                        } more: {
                            Text("\(record.name), \(Day.inWords(record.day))").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).multilineTextAlignment(.leading)
                        }
                    }
                    .buttonStyle(.plain)
                }
                if let volume = home.volume {
                    Button { route.tab = .progress } label: {
                        Tile(name: "Lifted this week", icon: "scalemass.fill") {
                            let tonnes = volume.week >= 1000
                            Text(tonnes ? (volume.week / 1000).estimate : volume.week.whole).font(.spot(29, .black, relativeTo: .title)) + Text(tonnes ? " tonnes" : " kg").font(.spot(15, .bold)).foregroundStyle(Theme.quiet)
                        } more: {
                            WeekBars(bars: volume.bars)
                        }
                    }
                    .buttonStyle(.plain)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
        }
        if let badge = home.nextBadge, !home.workouts.isEmpty {
            NavigationLink { BadgesView() } label: {
                Card {
                    HStack(spacing: 15) {
                        Medal(badge: badge, size: 56)
                        VStack(alignment: .leading, spacing: 5) {
                            Text("Next badge").font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                            Text(badge.name).font(.spot(18, .black)).foregroundStyle(Theme.text)
                            Meter(share: badge.percent / 100)
                            Text(badge.note).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                        }
                        .multilineTextAlignment(.leading)
                    }
                }
            }
            .buttonStyle(.plain).accessibilityIdentifier("next-badge")
        }
    }

    private var finish: some View {
        Button("Finish workout") { finishing = true }.buttonStyle(BigButton())
    }

    @ViewBuilder private func others(_ home: Home) -> some View {
        let shown = gym.weekday ?? Day.weekday()
        let days = home.week.filter { $0.weekday != shown }
        if !days.isEmpty || gym.weekday != nil {
            VStack(spacing: 10) {
                SectionTitle(words: "Another day's workout")
                ScrollView(.horizontal) {
                    HStack(spacing: 8) {
                        if gym.weekday != nil { chip("Back to today", nil, day: nil) }
                        ForEach(days) { chip(Day.name($0.weekday), $0.title, day: $0.weekday) }
                    }
                }
                .scrollIndicators(.hidden)
                .scrollClipDisabled()
                .modifier(Sideways())
            }
            .padding(.top, 8)
        }
    }

    private func chip(_ name: String, _ detail: String?, day: Int?) -> some View {
        Button { Task { await gym.show(weekday: day) } } label: {
            VStack(alignment: .leading, spacing: 1) {
                Text(name).font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(day == nil ? Theme.lime : Theme.text)
                if let detail { Text(detail).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet) }
            }
            .padding(.horizontal, 14).frame(minHeight: 56)
            .background(Theme.card, in: .rect(cornerRadius: 17))
        }
        .buttonStyle(.plain)
    }

    @ViewBuilder private func recent(_ home: Home) -> some View {
        if !home.workouts.isEmpty {
            VStack(spacing: 10) {
                HStack {
                    SectionTitle(words: "Recent workouts")
                    NavigationLink { WorkoutsView() } label: { Text("See all").font(.spot(16, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 44).contentShape(.rect) }
                        .buttonStyle(.plain).fixedSize().accessibilityIdentifier("all-workouts")
                }
                ForEach(home.workouts.prefix(4)) { item in
                    NavigationLink { WorkoutView(summary: item) } label: { WorkoutRow(item: item) }.buttonStyle(.plain)
                }
            }
            .padding(.top, 8)
        }
    }
}

extension PlannedExercise {
    var exercise: Exercise {
        Exercise(name: name, equipment: equipment, group: "", picture: picture, words: "", weight: weight, reps: reps, last: last, yours: last != nil)
    }
}

struct StreakCard: View {
    var streak: Streak

    var body: some View {
        Card(padding: 14) {
            HStack(spacing: 12) {
                Image(systemName: "flame.fill").font(.system(size: 26)).foregroundStyle(Theme.flame)
                VStack(alignment: .leading, spacing: 1) {
                    Text(streak.days == 0 ? "Start a streak" : "\(streak.days)-day streak").font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    Text(note).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                }
                Spacer(minLength: 6)
                HStack(spacing: 5) {
                    ForEach(Array(streak.week.enumerated()), id: \.offset) { day, trained in
                        VStack(spacing: 4) {
                            Text(String(Day.name(day).prefix(1))).font(.spot(11, .bold, relativeTo: .caption2)).foregroundStyle(Theme.quiet)
                            Circle().fill(trained ? Theme.lime : Theme.raised).frame(width: 13, height: 13)
                                .overlay { if day == Day.weekday() { Circle().stroke(Theme.text, lineWidth: 1.5).padding(-3) } }
                        }
                    }
                }
                .accessibilityHidden(true)
            }
        }
        .accessibilityElement(children: .combine)
    }

    private var note: String {
        if streak.trainedToday { return "Done for today" }
        guard let deadline = streak.deadline else { return "Log a set to begin" }
        return Day.words(deadline) == "Today" ? "Train today to keep it" : "Train by \(Day.words(deadline))"
    }
}

struct PlanRow: View {
    var item: PlannedExercise

    var body: some View {
        HStack(spacing: 13) {
            LiftPicture(path: item.picture)
            VStack(alignment: .leading, spacing: 2) {
                Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                Text(words).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            Spacer(minLength: 4)
            if item.done.isEmpty {
                Image(systemName: "chevron.right").font(.system(size: 14, weight: .bold)).foregroundStyle(Theme.quiet)
            } else {
                Label(plural(item.done.filter { !$0.drop }.count, "set"), systemImage: "checkmark.circle.fill")
                    .font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
            }
        }
        .padding(.horizontal, 14).padding(.vertical, 9)
        .contentShape(.rect)
    }

    private var words: String {
        if let last = item.done.last(where: { !$0.drop }) { return setText(last.weight, last.reps) }
        guard let weight = item.weight, let reps = item.reps else { return "First time. Start light." }
        return "\(setText(weight, reps)), \(plural(item.sets, "set"))"
    }
}

/// What to lift next, on a day without a plan.
struct NextUpCard: View {
    @Environment(\.log) private var log
    var next: Home.NextUp

    var body: some View {
        VStack(alignment: .leading, spacing: 7) {
            HStack(spacing: 10) {
                Text("Next up").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
                Text(next.change).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.lime).padding(.horizontal, 11).padding(.vertical, 5).background(Theme.lime.opacity(0.2), in: .capsule)
            }
            Text(next.name).font(.spot(25, .black, relativeTo: .title2)).tracking(-0.5).foregroundStyle(Theme.text)
            HStack(alignment: .firstTextBaseline, spacing: 7) {
                Text(next.weight.plain).font(.spot(56, .black, relativeTo: .largeTitle)).tracking(-2)
                Text("kg\(next.equipment == "dumbbell" ? " each" : "") × \(next.reps)").font(.spot(21, .black, relativeTo: .title3))
            }
            .foregroundStyle(Theme.text).accessibilityElement(children: .combine)
            Text("\(next.why) Last time \(setText(next.last.weight, next.last.reps)), \(Day.inWords(next.lastDay)).").font(.spot(16)).foregroundStyle(Theme.text.opacity(0.8))
            if next.equipment == "barbell", let plates = Plates(next.weight) { Text(plates.words).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet) }
            Button("Log this set") {
                log(Exercise(name: next.name, equipment: next.equipment, group: "", picture: next.picture, words: "", weight: next.weight, reps: next.reps, last: next.last, yours: true))
            }
            .buttonStyle(BigButton()).padding(.top, 9).accessibilityIdentifier("log-next")
        }
        .padding(20).frame(maxWidth: .infinity, alignment: .leading)
        .background {
            Image("Plates").resizable().scaledToFill()
                .overlay(LinearGradient(colors: [Theme.card.opacity(0.94), Theme.card.opacity(0.45)], startPoint: .leading, endPoint: .trailing))
                .accessibilityHidden(true)
        }
        .clipShape(.rect(cornerRadius: 24))
    }
}

/// What people your size usually squat, bench and deadlift, next to your best.
struct UsualCard: View {
    var usual: Home.Usually
    var bodyweight: Double?

    var body: some View {
        NavigationLink { AveragesView() } label: {
            Card {
                VStack(alignment: .leading, spacing: 11) {
                    HStack {
                        Text("People like you lift").font(.spot(18, .black)).foregroundStyle(Theme.text)
                        Spacer()
                        Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
                    }
                    ForEach(usual.rows) { row in
                        HStack(alignment: .firstTextBaseline, spacing: 12) {
                            Text(row.name).font(.spot(16, .bold)).foregroundStyle(Theme.text)
                            Spacer(minLength: 0)
                            Text("\(row.range) kg").font(.spot(16)).foregroundStyle(Theme.quiet)
                            Text(row.mine.map { "You: \($0.whole)" } ?? "Not logged").font(.spot(16, .bold)).foregroundStyle((row.gap ?? -1) > -0.5 ? Theme.lime : Theme.text)
                                .frame(minWidth: 84, alignment: .trailing)
                        }
                    }
                    Text(note).font(.spot(usual.rows.isEmpty ? 16 : 14)).foregroundStyle(Theme.quiet).multilineTextAlignment(.leading)
                }
            }
            .contentShape(.rect)
        }
        .buttonStyle(.plain).accessibilityElement(children: .combine).accessibilityIdentifier("usual-card")
    }

    private var note: String {
        if !usual.rows.isEmpty { return "For \(usual.time ?? "your time") of lifting at \((bodyweight ?? 0).plain) kg." }
        if usual.underAge { return "These numbers are for adults, so they show up once you're 18." }
        return "Add your \(listed(usual.missing)) to see what people like you squat, bench and deadlift."
    }
}

struct FoodCard: View {
    var food: Home.Food

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 13) {
                HStack {
                    Text("Food today").font(.spot(18, .black)).foregroundStyle(Theme.text)
                    Spacer()
                    Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
                }
                HStack(spacing: 18) {
                    KcalRing(eaten: food.eaten.kcal, target: food.targets.kcal, size: 100, left: true, hole: Theme.card)
                    VStack(spacing: 10) {
                        row("Protein", food.eaten.protein, food.targets.protein, Theme.protein)
                        row("Carbs", food.eaten.carbs, food.targets.carbs, Theme.carbs)
                        row("Fat", food.eaten.fat, food.targets.fat, Theme.fat)
                    }
                }
            }
        }
        .contentShape(.rect)
        .accessibilityElement(children: .combine)
    }

    private func row(_ name: String, _ value: Double, _ target: Int?, _ colour: Color) -> some View {
        VStack(spacing: 5) {
            HStack {
                Text(name).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                Spacer()
                Text(target.map { "\(value.whole) / \($0) g" } ?? "\(value.whole) g").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
            }
            Meter(share: target.map { $0 > 0 ? value / Double($0) : 0 } ?? 0, colour: colour)
        }
    }
}

/// What the last seven days trained, on the body.
struct MusclesCard: View {
    @Environment(Route.self) private var route
    var muscles: Home.Muscles

    var body: some View {
        let trained = muscles.areas.filter { $0.sets > 0 }.sorted { $0.sets > $1.sets }
        let missed = muscles.areas.filter { $0.sets == 0 }
        Card {
            VStack(alignment: .leading, spacing: 14) {
                Text("Muscles, last 7 days").font(.spot(18, .black)).foregroundStyle(Theme.text)
                HStack(spacing: 16) {
                    let levels = Dictionary(uniqueKeysWithValues: muscles.areas.map { ($0.key, $0.level) })
                    HStack(spacing: 8) {
                        BodyMap(front: true, levels: levels)
                        BodyMap(front: false, levels: levels)
                    }
                    .frame(width: 176)
                    VStack(spacing: 9) {
                        if trained.isEmpty { Text("Nothing yet this week.").font(.spot(16)).foregroundStyle(Theme.quiet).frame(maxWidth: .infinity, alignment: .leading) }
                        ForEach(trained.prefix(5)) { area in
                            HStack {
                                Text(area.name).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.8)
                                Spacer(minLength: 4)
                                Text(plural(area.sets, "set")).font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text).fixedSize()
                            }
                        }
                    }
                }
                if !missed.isEmpty {
                    Text(trained.isEmpty ? "Find exercises for" : "Still to train").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                    Flow(spacing: 8) {
                        ForEach(missed.prefix(4)) { area in
                            Button(area.name) {
                                route.filter = .init(muscle: area.key)
                                route.tab = .log
                            }
                            .buttonStyle(ChipStyle(resting: Theme.raised))
                        }
                    }
                }
                if !muscles.unknown.isEmpty {
                    Text("Doesn't count \(muscles.unknown.prefix(2).joined(separator: " or "))\(muscles.unknown.count > 2 ? " and others" : ""), as the exercise list doesn't have \(muscles.unknown.count == 1 ? "it" : "them").")
                        .font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                }
            }
        }
    }
}

/// Half a row on Today: a big number with a line under it.
struct Tile<More: View>: View {
    var name: String
    var icon: String
    @ViewBuilder var value: () -> Text
    @ViewBuilder var more: () -> More

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Label(name, systemImage: icon).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.quiet).lineLimit(1).minimumScaleFactor(0.8)
            value().foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.6)
            more()
            Spacer(minLength: 0)
        }
        .padding(15).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(Theme.card, in: .rect(cornerRadius: 22)).contentShape(.rect)
        .accessibilityElement(children: .combine)
    }
}

/// The last eight weeks, with this one lit up.
struct WeekBars: View {
    var bars: [Double]

    var body: some View {
        HStack(alignment: .bottom, spacing: 4) {
            ForEach(Array(bars.enumerated()), id: \.offset) { at, share in
                UnevenRoundedRectangle(topLeadingRadius: 4, topTrailingRadius: 4).fill(at == bars.count - 1 ? Theme.lime : Theme.line.opacity(0.75))
                    .frame(height: max(3, 38 * CGFloat(share) / 100))
            }
        }
        .frame(height: 38, alignment: .bottom).padding(.top, 4)
        .accessibilityHidden(true)
    }
}

/// The example workouts, and how to be rid of them.
struct SampleCard: View {
    @Environment(Gym.self) private var gym
    @State private var removing = false

    var body: some View {
        Card {
            HStack(spacing: 12) {
                Text("These are sample workouts. Remove them when you're ready to log your own.").font(.spot(16)).foregroundStyle(Theme.text)
                Spacer(minLength: 0)
                Button("Remove") { removing = true }.buttonStyle(ChipStyle(resting: Theme.raised)).fixedSize()
            }
        }
        .confirmationDialog("Remove the sample workouts?", isPresented: $removing, titleVisibility: .visible) {
            Button("Remove them", role: .destructive) {
                Task {
                    do { try await gym.api.removeSample() } catch { gym.meet(error) }
                    await gym.changedLog()
                }
            }
        } message: {
            Text("Anything you've logged yourself stays.")
        }
    }
}
