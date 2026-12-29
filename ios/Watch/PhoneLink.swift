import Foundation
import WatchConnectivity

/// Hears from the iPhone who's signed in.
final class PhoneLink: NSObject, WCSessionDelegate, @unchecked Sendable {
    static let shared = PhoneLink()
    private var heard: (@MainActor (String?) -> Void)?

    func start(_ heard: @escaping @MainActor (String?) -> Void) {
        self.heard = heard
        WCSession.default.delegate = self
        WCSession.default.activate()
    }

    private func take(_ message: [String: Any]) {
        guard let key = message["key"] as? String else { return }
        let heard = heard
        Task { @MainActor in
            if key.isEmpty { heard?(nil) } else if key != Keychain.read() { heard?(key) }
        }
    }

    func session(_ session: WCSession, activationDidCompleteWith state: WCSessionActivationState, error: Error?) {
        take(session.receivedApplicationContext)
    }

    func session(_ session: WCSession, didReceiveApplicationContext context: [String: Any]) { take(context) }
}
