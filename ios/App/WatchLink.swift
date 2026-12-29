import Foundation
import WatchConnectivity

/// Signs the watch in, by handing it this phone's key over Apple's own encrypted link.
final class WatchLink: NSObject, WCSessionDelegate, @unchecked Sendable {
    static let shared = WatchLink()
    private let lock = NSLock()
    private var waiting: [String: Any]?

    func start() {
        guard WCSession.isSupported() else { return }
        WCSession.default.delegate = self
        WCSession.default.activate()
    }

    func share(key: String?, server: URL?) {
        lock.withLock { waiting = ["key": key ?? "", "server": server?.absoluteString ?? ""] }
        send()
    }

    private func send() {
        guard WCSession.isSupported(), WCSession.default.activationState == .activated else { return }
        guard WCSession.default.isPaired, WCSession.default.isWatchAppInstalled else { return }
        guard let message = lock.withLock({ waiting }) else { return }
        try? WCSession.default.updateApplicationContext(message)
    }

    func session(_ session: WCSession, activationDidCompleteWith state: WCSessionActivationState, error: Error?) { send() }
    func sessionWatchStateDidChange(_ session: WCSession) { send() }
    func sessionDidBecomeInactive(_ session: WCSession) {}
    func sessionDidDeactivate(_ session: WCSession) { WCSession.default.activate() }
}
