#if os(iOS)
import ActivityKit
import AppIntents
import SwiftUI
import WidgetKit

/// What the widgets show on a day, worked out from the last time the app looked.
struct Glance {
    var date: Date
    var title: String?
    var next: String?
    var done = 0
    var total = 0
    var streak = 0
    var trained = false
    var week = [Bool](repeating: false, count: 7)
    var signedIn = true

    static let sample = Glance(
        date: .now, title: "Back and biceps", next: "Lat pulldown", done: 2, total: 5, streak: 12, trained: true,
        week: [true, false, true, true, false, false, false])

    init(
        date: Date, title: String?, next: String?, done: Int, total: Int, streak: Int, trained: Bool, week: [Bool]
    ) {
        (self.date, self.title, self.next, self.done, self.total) = (date, title, next, done, total)
        (self.streak, self.trained, self.week) = (streak, trained, week)
    }

    init(_ home: Home?, on date: Date) {
        self.date = date
        guard let home else { signedIn = false; return }
        let weekday = Day.weekday(date), sameDay = Day.text(date) == home.date
        if sameDay, let plan = home.plan, plan.weekday == weekday {
            title = plan.title
            next = plan.exercises.first { $0.done.isEmpty }?.name
            (done, total) = (plan.done, plan.total)
        } else if let day = home.week.first(where: { $0.weekday == weekday }) {
            title = day.title
            total = day.count
        }
        trained = sameDay && home.streak.trainedToday
        // Past the last day to train, the streak has gone, even if the app hasn't been opened to see it.
        let over = home.streak.deadline.map { Day.text(date) > $0 } ?? true
        streak = over ? 0 : home.streak.days
        let sinceMonday = Calendar(identifier: .iso8601)
        if sinceMonday.isDate(Day.date(home.date), equalTo: date, toGranularity: .weekOfYear) { week = home.streak.week }
    }
}

struct TodayGlance: View {
    var glance: Glance
    var family: WidgetFamily

    private var title: String { glance.signedIn ? (glance.title ?? "Rest day") : "Sign in" }
    private var detail: String {
        if !glance.signedIn { return "Open the app to start" }
        if glance.title == nil { return "Nothing planned" }
        if glance.done >= glance.total, glance.total > 0 { return "All done" }
        return glance.next.map { "Next: \($0)" } ?? plural(glance.total, "exercise")
    }

    var body: some View {
        Group {
            if family == .accessoryRectangular {
                VStack(alignment: .leading, spacing: 1) {
                    Text(title).font(.headline).widgetAccentable()
                    Text(detail).font(.subheadline)
                    if glance.total > 0 { ProgressView(value: Double(glance.done), total: Double(glance.total)) }
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            } else {
                HStack(spacing: 16) {
                    VStack(alignment: .leading, spacing: 4) {
                        HStack {
                            Image("Mark").resizable().scaledToFit().frame(width: 26, height: 26).accessibilityHidden(true)
                            Spacer()
                            if glance.streak > 0 {
                                Label("\(glance.streak)", systemImage: "flame.fill").font(.spot(15, .bold)).foregroundStyle(Theme.flame)
                                    .labelStyle(.titleAndIcon).accessibilityLabel("\(glance.streak)-day streak")
                            }
                        }
                        Spacer(minLength: 0)
                        Text(title).font(.spot(family == .systemSmall ? 21 : 25, .black)).tracking(-0.5).foregroundStyle(Theme.text)
                            .lineLimit(2).minimumScaleFactor(0.7)
                        Text(detail).font(.spot(14)).foregroundStyle(Theme.quiet).lineLimit(1)
                        if family == .systemSmall, glance.total > 0 { ProgressDots(done: glance.done, total: glance.total).padding(.top, 4) }
                    }
                    if family == .systemMedium, glance.signedIn {
                        Dial(done: glance.done, total: glance.total).frame(width: 104, height: 104)
                    }
                }
            }
        }
    }
}

struct ProgressDots: View {
    var done: Int
    var total: Int
    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<min(total, 10), id: \.self) { at in
                Capsule().fill(at < done ? Theme.lime : Theme.raised).frame(height: 5)
            }
        }
        .accessibilityLabel("\(done) of \(total) done")
    }
}

struct Dial: View {
    var done: Int
    var total: Int
    var body: some View {
        ZStack {
            Circle().stroke(Theme.raised, lineWidth: 11)
            Circle().trim(from: 0, to: total > 0 ? Double(done) / Double(total) : 0)
                .stroke(Theme.lime, style: .init(lineWidth: 11, lineCap: .round)).rotationEffect(.degrees(-90))
            if total > 0 {
                Text("\(done)/\(total)").font(.spot(25, .black)).foregroundStyle(Theme.text)
            } else {
                Image(systemName: "moon.zzz.fill").font(.title2).foregroundStyle(Theme.quiet)
            }
        }
        .padding(6)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(total > 0 ? "\(done) of \(total) done" : "Rest day")
    }
}

struct StreakGlance: View {
    var glance: Glance
    var family: WidgetFamily

    var body: some View {
        Group {
            switch family {
            case .accessoryInline:
                Label("\(glance.streak)-day streak", systemImage: "flame.fill")
            case .accessoryCircular:
                ZStack {
                    AccessoryWidgetBackground()
                    VStack(spacing: -1) {
                        Image(systemName: "flame.fill").font(.system(size: 15)).widgetAccentable()
                        Text("\(glance.streak)").font(.system(size: 20, weight: .heavy)).minimumScaleFactor(0.6)
                    }
                }
                .accessibilityElement(children: .ignore).accessibilityLabel("\(glance.streak)-day streak")
            default:
                VStack(alignment: .leading, spacing: 0) {
                    Image(systemName: "flame.fill").font(.system(size: 28)).foregroundStyle(Theme.flame).accessibilityHidden(true)
                    Spacer(minLength: 0)
                    Text("\(glance.streak)").font(.spot(46, .black)).tracking(-1.5).foregroundStyle(Theme.text).minimumScaleFactor(0.6).lineLimit(1)
                    Text(glance.trained ? "day streak, done today" : "day streak").font(.spot(14)).foregroundStyle(Theme.quiet).lineLimit(1).minimumScaleFactor(0.8)
                    HStack(spacing: 5) {
                        ForEach(Array(glance.week.enumerated()), id: \.offset) { _, trained in
                            Circle().fill(trained ? Theme.lime : Theme.raised).frame(maxWidth: 12, maxHeight: 12)
                        }
                    }
                    .padding(.top, 8).accessibilityHidden(true)
                }
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }
}

struct Countdown: View {
    var state: RestAttributes.ContentState
    var over: Bool
    var body: some View {
        if over || state.ends <= state.started {
            Text("Go")
        } else {
            Text(timerInterval: state.started...state.ends, countsDown: true).monospacedDigit().multilineTextAlignment(.leading)
        }
    }
}

struct RestButtons: View {
    var body: some View {
        HStack(spacing: 8) {
            Button(intent: MoreRest()) { Text("+30").font(.spot(16, .bold)).frame(width: 50, height: 50) }
                .foregroundStyle(Theme.text).background(Theme.raised, in: .circle).accessibilityLabel("Rest 30 seconds longer")
            Button(intent: EndRest()) { Image(systemName: "checkmark").font(.system(size: 18, weight: .heavy)).frame(width: 50, height: 50) }
                .foregroundStyle(Theme.onLime).background(Theme.lime, in: .circle).accessibilityLabel("Stop the rest timer")
        }
        .buttonStyle(.plain)
    }
}
#endif
