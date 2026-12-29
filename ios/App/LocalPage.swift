import SwiftUI
import WebKit

/// A web page that's part of the app, for work the website already does in JavaScript: drawing photos and naming
/// food. It runs on the phone, only sees what the app hands it, and can't go anywhere else.
@MainActor
final class LocalPage {
    let web: WKWebView
    /// Hears what the page says: a name, and sometimes a value.
    var heard: (String, Any?) -> Void = { _, _ in }
    /// What the page said the last time something went wrong. For whoever's fixing it, not for the screen.
    private(set) var trouble: String?
    private let files: Files
    private let ears = Ears()
    private var ready = false
    private var waiting: [CheckedContinuation<Void, Never>] = []

    /// Opens index.html in one of the app's bundles. `kept` is a folder for bigger files it asks for by name.
    init(_ bundle: String, kept: URL? = nil) {
        files = Files(folders: [Bundle.main.url(forResource: bundle, withExtension: "bundle"), kept].compactMap { $0 })
        let settings = WKWebViewConfiguration()
        settings.setURLSchemeHandler(files, forURLScheme: Files.scheme)
        settings.userContentController.add(ears, name: "page")
        settings.allowsInlineMediaPlayback = true
        settings.mediaTypesRequiringUserActionForPlayback = []
        settings.websiteDataStore = .nonPersistent()
        web = WKWebView(frame: CGRect(x: 0, y: 0, width: 300, height: 340), configuration: settings)
        web.isOpaque = false
        web.backgroundColor = .clear
        web.scrollView.backgroundColor = .clear
        web.scrollView.isScrollEnabled = false
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.uiDelegate = ears
        web.navigationDelegate = ears
        ears.page = self
        web.load(URLRequest(url: Files.address("index.html")))
    }

    /// Runs some JavaScript in the page, and waits for its answer.
    @discardableResult func run(_ script: String, _ values: [String: Any] = [:]) async throws -> Any? {
        await untilReady()
        do {
            return try await web.callAsyncJavaScript(script, arguments: values, in: nil, contentWorld: .page)
        } catch {
            trouble = (error as NSError).userInfo["WKJavaScriptExceptionMessage"] as? String ?? error.localizedDescription
            throw error
        }
    }

    /// For things that happen many times a second, and don't need an answer.
    func tell(_ script: String, _ values: [String: Any] = [:]) {
        web.callAsyncJavaScript(script, arguments: values, in: nil, in: .page, completionHandler: nil)
    }

    /// Something for the page to pick up, under the name this gives back.
    func lend(_ data: Data, _ type: String = "jpg") -> String { files.lend(data, type) }

    private func untilReady() async {
        guard !ready else { return }
        await withCheckedContinuation { waiting.append($0) }
    }

    fileprivate func said(_ name: String, _ value: Any?) {
        guard name == "ready" else { return heard(name, value) }
        ready = true
        waiting.forEach { $0.resume() }
        waiting = []
    }

    /// The phone stopped the page, to get its memory back. It starts again, with nothing on it.
    fileprivate func stopped() {
        ready = false
        heard("stopped", nil)
        web.load(URLRequest(url: Files.address("index.html")))
    }
}

/// Hears what the page says. The page would keep whoever listens alive, so this isn't the one that's listening.
private final class Ears: NSObject, WKScriptMessageHandler, WKUIDelegate, WKNavigationDelegate {
    weak var page: LocalPage?

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let said = message.body as? [String: Any], let name = said["name"] as? String else { return }
        page?.said(name, said["value"])
    }

    /// The phone has already asked about the camera, so the page doesn't ask again.
    func webView(
        _ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
        decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void
    ) { decisionHandler(type == .camera ? .grant : .deny) }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { page?.stopped() }
}

/// Hands the page its own files, and whatever the app lends it.
private final class Files: NSObject, WKURLSchemeHandler {
    static let scheme = "spot"
    private static let types = [
        "html": "text/html", "js": "text/javascript", "mjs": "text/javascript", "wasm": "application/wasm", "json": "application/json", "svg": "image/svg+xml", "webp": "image/webp",
        "woff2": "font/woff2", "jpg": "image/jpeg",
    ]
    private let folders: [URL]
    private var lent: (name: String, data: Data)?
    private var count = 0

    init(folders: [URL]) { self.folders = folders }

    /// Calling it localhost makes it a page the camera is allowed in.
    static func address(_ file: String) -> URL { URL(string: "\(scheme)://localhost/\(file)")! }

    /// Keeps the last thing lent. A new name each time, so the page never gets an old one.
    func lend(_ data: Data, _ type: String) -> String {
        count += 1
        let name = "lent-\(count).\(type)"
        lent = (name, data)
        return name
    }

    func webView(_ webView: WKWebView, start task: any WKURLSchemeTask) {
        let url = task.request.url ?? Self.address(""), name = url.lastPathComponent
        let data = name == lent?.name ? lent?.data : folders.lazy.compactMap { try? Data(contentsOf: $0.appendingPathComponent(name), options: .mappedIfSafe) }.first
        let kind = Self.types[url.pathExtension] ?? "application/octet-stream"
        guard let data, let answer = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": kind, "Content-Length": "\(data.count)"]) else {
            return task.didFailWithError(URLError(.fileDoesNotExist))
        }
        task.didReceive(answer)
        task.didReceive(data)
        task.didFinish()
    }

    func webView(_ webView: WKWebView, stop task: any WKURLSchemeTask) {}
}

struct PageView: UIViewRepresentable {
    var page: LocalPage

    func makeUIView(context: Context) -> WKWebView { page.web }
    func updateUIView(_ view: WKWebView, context: Context) {}
}
