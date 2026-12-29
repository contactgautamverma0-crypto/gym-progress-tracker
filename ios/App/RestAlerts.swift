import ActivityKit
import Foundation
import UserNotifications

/// Keeps the notification and the Lock Screen timer in step with the rest timer.
@MainActor
enum RestAlerts {
    private static let name = "rest-over"
    private static var latest: Task<Void, Never>?

    static func follow(_ timer: Rest.Running?) {
        let before = latest
        latest = Task {
            await before?.value  // one at a time, so a quick stop can't overtake a start
            await notify(timer)
            await show(timer)
        }
    }

    private static func notify(_ timer: Rest.Running?) async {
        let center = UNUserNotificationCenter.current()
        center.removePendingNotificationRequests(withIdentifiers: [name])
        center.removeDeliveredNotifications(withIdentifiers: [name])
        guard let timer, timer.ends > .now else { return }
        guard (try? await center.requestAuthorization(options: [.alert, .sound])) == true else { return }
        let note = UNMutableNotificationContent()
        note.title = "Rest's over"
        note.body = "Next set of \(timer.exercise). Let's go."
        note.sound = .default
        note.interruptionLevel = .active
        let wait = max(1, timer.ends.timeIntervalSinceNow)
        try? await center.add(UNNotificationRequest(
            identifier: name, content: note, trigger: UNTimeIntervalNotificationTrigger(timeInterval: wait, repeats: false)))
    }

    private static func show(_ timer: Rest.Running?) async {
        let running = Activity<RestAttributes>.activities
        guard let timer else {
            for activity in running { await activity.end(nil, dismissalPolicy: .immediate) }
            return
        }
        let state = RestAttributes.ContentState(started: timer.started, ends: timer.ends, exercise: timer.exercise)
        let content = ActivityContent(state: state, staleDate: timer.ends)
        if let current = running.first(where: { $0.activityState == .active || $0.activityState == .stale }) {
            await current.update(content)
        } else if ActivityAuthorizationInfo().areActivitiesEnabled {
            _ = try? Activity.request(attributes: RestAttributes(), content: content)
        }
    }
}
