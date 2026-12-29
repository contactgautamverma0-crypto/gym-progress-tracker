import SwiftUI

struct TodayView: View {
    @Environment(Gym.self) private var gym
    var log: (Exercise) -> Void
    @State private var finishing = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 14) {
                    if let home = gym.home {
                        StreakCard(streak: home.streak)
                        plan(home)
                        if !home.today.isEmpty { finish }
                        others(home)
                        recent(home)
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
            .refreshable { await gym.refresh() }
            .screen()
            .navigationTitle(title)
            .toolbar {
                ToolbarItem(placement: .principal) {
                    Image("Word").resizable().scaledToFit().frame(height: 21).accessibilityLabel("Spot Me Bro")
                }
                ToolbarItem(placement: .topBarLeading) {
                    NavigationLink { PlanView() } label: { Image(systemName: "calendar") }.accessibilityLabel("Weekly plan")
                }
                ToolbarItem(placement: .topBarTrailing) {
                    if !gym.outbox.isEmpty {
                        Label("\(gym.outbox.count) to send", systemImage: "arrow.up.circle").font(.spot(14, .bold)).foregroundStyle(Theme.quiet)
                    }
                }
            }
            .navigationDestination(for: WorkoutSummary.self) { WorkoutView(summary: $0) }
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
                SectionTitle(words: "Recent workouts")
                ForEach(home.workouts.prefix(12)) { item in
                    NavigationLink(value: item) { WorkoutRow(item: item) }.buttonStyle(.plain)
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

struct WorkoutRow: View {
    var item: WorkoutSummary

    var body: some View {
        Card(padding: 15) {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 8) {
                        Text(item.title).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                        if item.records > 0 {
                            Label("\(item.records)", systemImage: "trophy.fill").font(.spot(13, .bold, relativeTo: .caption))
                                .foregroundStyle(Theme.lime).accessibilityLabel(plural(item.records, "record"))
                        }
                    }
                    Text(([Day.words(item.day)] + (item.sets > 0 ? [plural(item.sets, "set")] : []) + item.cardio).joined(separator: " · "))
                        .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).lineLimit(1)
                }
                Spacer()
                if item.sets > 0 { Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet) }
            }
        }
        .contentShape(.rect)
    }
}

struct WorkoutView: View {
    @Environment(Gym.self) private var gym
    var summary: WorkoutSummary
    @State private var detail: WorkoutDetail?
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(spacing: 12) {
                Card {
                    HStack {
                        Stat(value: "\(summary.sets)", label: "sets")
                        Stat(value: "\(summary.heaviest.plain) kg", label: "heaviest")
                        Stat(value: "\(summary.records)", label: summary.records == 1 ? "record" : "records")
                    }
                }
                if let detail {
                    ForEach(detail.exercises) { entry in
                        Card {
                            HStack(alignment: .top, spacing: 13) {
                                LiftPicture(path: entry.picture)
                                VStack(alignment: .leading, spacing: 6) {
                                    HStack(spacing: 7) {
                                        Text(entry.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                        if entry.record { Image(systemName: "trophy.fill").font(.footnote).foregroundStyle(Theme.lime).accessibilityLabel("New record") }
                                    }
                                    ForEach(entry.sets) { item in
                                        Text((item.drop ? "Drop: " : "") + setText(item.weight, item.reps))
                                            .font(.spot(16)).foregroundStyle(item.drop ? Theme.quiet : Theme.text).monospacedDigit()
                                    }
                                }
                            }
                        }
                    }
                } else if let problem {
                    Text(problem).font(.spot(16)).foregroundStyle(Theme.quiet).padding(.top, 30)
                } else {
                    ProgressView().padding(.top, 40)
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle(summary.title)
        .navigationBarTitleDisplayMode(.inline)
        .task {
            do { detail = try await gym.api.workout(summary.day) } catch { problem = error.localizedDescription }
        }
    }
}
