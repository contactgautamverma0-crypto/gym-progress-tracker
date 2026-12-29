import ActivityKit
import AppIntents
import SwiftUI
import WidgetKit

@main
struct SpotWidgets: WidgetBundle {
    var body: some Widget {
        TodayWidget()
        StreakWidget()
        RestTimerActivity()
    }
}

extension Glance: TimelineEntry {}

struct Glances: TimelineProvider {
    func placeholder(in context: Context) -> Glance { .sample }

    func getSnapshot(in context: Context, completion: @escaping (Glance) -> Void) {
        completion(context.isPreview ? .sample : Glance(Shelf.read("home"), on: .now))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<Glance>) -> Void) {
        let home: Home? = Shelf.read("home")
        let midnight = Calendar.current.startOfDay(for: .now)
        // Now, then each midnight for a week, so the day is right even if the app isn't opened.
        let mornings = (1...6).compactMap { Calendar.current.date(byAdding: .day, value: $0, to: midnight) }
        completion(Timeline(entries: ([.now] + mornings).map { Glance(home, on: $0) }, policy: .atEnd))
    }
}

/// Tells the view its size, and gives it the app's background and where a tap goes.
struct Framed<Content: View>: View {
    @Environment(\.widgetFamily) private var family
    var glance: Glance
    @ViewBuilder var content: (Glance, WidgetFamily) -> Content

    var body: some View {
        content(glance, family)
            .widgetURL(URL(string: glance.title == nil && glance.signedIn ? "spotmebro://log" : "spotmebro://today"))
            .containerBackground(Theme.background, for: .widget)
    }
}

struct TodayWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "today", provider: Glances()) { Framed(glance: $0) { TodayGlance(glance: $0, family: $1) } }
            .configurationDisplayName("Today's workout")
            .description("What you're training today, and how far through it you are.")
            .supportedFamilies([.systemSmall, .systemMedium, .accessoryRectangular])
    }
}

struct StreakWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "streak", provider: Glances()) { Framed(glance: $0) { StreakGlance(glance: $0, family: $1) } }
            .configurationDisplayName("Streak")
            .description("How many days your streak has been going.")
            .supportedFamilies([.systemSmall, .accessoryCircular, .accessoryInline])
    }
}

/// The rest timer on the Lock Screen and in the Dynamic Island.
struct RestTimerActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: RestAttributes.self) { context in
            HStack(spacing: 16) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(context.isStale ? "Rest's over" : "Rest").font(.spot(15, .bold)).foregroundStyle(Theme.lime)
                    Countdown(state: context.state, over: context.isStale).font(.spot(44, .black)).foregroundStyle(Theme.text)
                    Text("Next: \(context.state.exercise)").font(.spot(15)).foregroundStyle(Theme.quiet).lineLimit(1)
                }
                Spacer(minLength: 0)
                RestButtons()
            }
            .padding(18)
            .activityBackgroundTint(Theme.background)
            .activitySystemActionForegroundColor(Theme.lime)
        } dynamicIsland: { context in
            DynamicIsland {
                DynamicIslandExpandedRegion(.leading) {
                    VStack(alignment: .leading, spacing: 0) {
                        Text(context.isStale ? "Rest's over" : "Rest").font(.spot(14, .bold)).foregroundStyle(Theme.lime)
                        Countdown(state: context.state, over: context.isStale).font(.spot(34, .black))
                    }
                    .padding(.leading, 6)
                }
                DynamicIslandExpandedRegion(.trailing) { RestButtons() }
                DynamicIslandExpandedRegion(.bottom) {
                    Text("Next: \(context.state.exercise)").font(.spot(15)).foregroundStyle(Theme.quiet).lineLimit(1)
                        .frame(maxWidth: .infinity, alignment: .leading).padding(.leading, 6)
                }
            } compactLeading: {
                Image(systemName: "timer").foregroundStyle(Theme.lime)
            } compactTrailing: {
                Countdown(state: context.state, over: context.isStale).font(.spot(15, .bold)).foregroundStyle(Theme.lime).frame(width: 44)
            } minimal: {
                Image(systemName: context.isStale ? "checkmark" : "timer").foregroundStyle(Theme.lime)
            }
            .keylineTint(Theme.lime)
        }
    }
}
