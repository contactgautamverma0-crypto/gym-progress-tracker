import Foundation
import UserNotifications
import WatchKit

/// Taps your wrist when the rest is over. During a workout the app is running, so it can do it itself.
@MainActor
enum WristTap {
    private static let name = "rest-over"
    private static var waiting: Task<Void, Never>?

    static func follow(_ timer: Rest.Running?) {
        waiting?.cancel()
        let center = UNUserNotificationCenter.current()
        center.removePendingNotificationRequests(withIdentifiers: [name])
        guard let timer, timer.ends > .now else { return }
        waiting = Task {
            if (try? await center.requestAuthorization(options: [.alert, .sound])) == true {
                let note = UNMutableNotificationContent()
                note.title = "Rest's over"
                note.body = "Next set of \(timer.exercise)."
                note.sound = .default
                let trigger = UNTimeIntervalNotificationTrigger(timeInterval: max(1, timer.ends.timeIntervalSinceNow), repeats: false)
                try? await center.add(UNNotificationRequest(identifier: name, content: note, trigger: trigger))
            }
            try? await Task.sleep(for: .seconds(max(0, timer.ends.timeIntervalSinceNow)))
            guard !Task.isCancelled else { return }
            WKInterfaceDevice.current().play(.notification)
        }
    }
}
