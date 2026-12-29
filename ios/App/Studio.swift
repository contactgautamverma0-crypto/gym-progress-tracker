import AVFoundation
import SwiftUI
import WebKit

/// The photo studio. The drawing is the website's own code, in a page that's part of the app (Studio.bundle), so a
/// photo comes out the same in both. Nothing leaves the phone unless you share it.
@MainActor @Observable
final class Studio {
    enum Kind: String, Hashable { case workout, meal }

    struct Style: Hashable, Identifiable {
        var id: String
        var name: String
    }

    /// A workout or a meal to put on the photo.
    struct Choice: Codable, Hashable, Identifiable {
        var value: String
        var label: String
        var id: String { value }
    }

    /// The parts of what's on the photo that the buttons need. The drawing code gets all of it.
    struct Details: Decodable {
        struct Record: Decodable {}

        var day: String
        var title: String
        var minutes: Int?
        var streak: Int?
        var records: [Record]?
    }

    struct Options: Equatable {
        var style = "receipt"
        var shape = "portrait"
        /// Empty matches the style.
        var look = ""
        var title = ""
        var minutes: Int?
        var spotter = ""
        var records = true
        var exercises = true
        var streak = true
    }

    /// How big the words or the photo are, whichever you're moving.
    struct Size: Equatable {
        var least = 0.35
        var most = 1.3
        var value = 1.0
        /// It's where it started, so there's nothing to put back.
        var usual = true
    }

    struct Place: Codable {
        var size: Double
        var x: Double
        var y: Double
    }

    struct Answer: Decodable {
        var photo: Details
        var choices: [Choice]
        var chosen: String
    }

    static let workoutStyles = [
        Style(id: "receipt", name: "Receipt"), Style(id: "muscles", name: "Muscles"), Style(id: "manga", name: "Manga"), Style(id: "brush", name: "Ink brush"), Style(id: "clean", name: "Clean"),
        Style(id: "big", name: "Big lift"), Style(id: "movie", name: "Movie"), Style(id: "cover", name: "Cover"), Style(id: "snapshot", name: "Snapshot"),
    ]
    static let mealStyles = workoutStyles.filter { $0.id != "muscles" }.map { $0.id == "big" ? Style(id: "big", name: "Big number") : $0 }
    static let shapes = [Style(id: "portrait", name: "Post"), Style(id: "story", name: "Story"), Style(id: "square", name: "Square")]
    static let looks = [
        Style(id: "", name: "Match style"), Style(id: "original", name: "Original"), Style(id: "midnight", name: "Midnight"), Style(id: "mono", name: "Black & white"), Style(id: "film", name: "Film"),
    ]
    static let backdrops = [Style(id: "gym-rack", name: "rack"), Style(id: "gym-neon", name: "neon sign")]

    private(set) var kind = Kind.workout
    private(set) var details: Details?
    private(set) var choices: [Choice] = []
    private(set) var chosen = ""
    var options = Options()
    private(set) var size = Size()
    /// Dragging moves the words, or the photo behind them.
    var movesWords = true { didSet { tell("app.moves(\(movesWords))") } }
    private(set) var thumbs: [String: UIImage] = [:]
    /// Which gym picture is behind the words. Nil is your own photo.
    private(set) var backdrop: String? = "gym-rack"
    /// Words to paste under the post, until you write your own.
    private(set) var written = ""
    private(set) var shown = false
    private(set) var touched = true
    private(set) var live = false
    private(set) var canFlip = false
    var problem: String?

    var styles: [Style] { kind == .meal ? Self.mealStyles : Self.workoutStyles }

    @ObservationIgnored let web: WKWebView
    @ObservationIgnored private let files = StudioFiles()
    @ObservationIgnored private let ears = StudioEars()
    @ObservationIgnored private var ready = false
    @ObservationIgnored private var waiting: [CheckedContinuation<Void, Never>] = []

    init() {
        let settings = WKWebViewConfiguration()
        settings.setURLSchemeHandler(files, forURLScheme: StudioFiles.scheme)
        settings.userContentController.add(ears, name: "studio")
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
        ears.studio = self
        web.load(URLRequest(url: StudioFiles.address("index.html")))
    }

    // MARK: What's on it

    /// Puts a workout or a meal on the photo. The latest one if it isn't said which.
    func show(_ kind: Kind, _ which: String?, api: API) async throws {
        let path = kind == .meal ? "/food/photo" + API.query(["of": which]) : "/photo" + API.query(["day": which])
        try await show(kind, try await api.bytes("GET", path))
    }

    func show(_ kind: Kind, _ data: Data) async throws {
        let answer: Answer = try API.read(data)
        guard let all = try JSONSerialization.jsonObject(with: data) as? [String: Any], let photo = all["photo"] else { return }
        self.kind = kind
        (details, choices, chosen) = (answer.photo, answer.choices, answer.chosen)
        options.title = answer.photo.title
        options.minutes = answer.photo.minutes
        if !styles.contains(where: { $0.id == options.style }) { options.style = styles[0].id }
        await untilReady()
        let places: [String: Place] = Shelf.read("photo-places") ?? [:]
        try await run(
            "await app.open(photo, options, styles, places)",
            ["photo": photo, "options": sent, "styles": styles.map(\.id), "places": places.mapValues { ["size": $0.size, "x": $0.x, "y": $0.y] }])
        shown = true
    }

    /// Passes on what the buttons say.
    func draw() {
        guard shown else { return }
        web.callAsyncJavaScript("app.set(options)", arguments: ["options": sent], in: nil, in: .page, completionHandler: nil)
    }

    private var sent: [String: Any] {
        var minutes: Any = NSNull()
        if let given = options.minutes, (1...600).contains(given) { minutes = given }
        return [
            "style": options.style, "shape": options.shape, "look": options.look, "title": options.title, "minutes": minutes, "spotter": options.spotter,
            "records": options.records, "exercises": options.exercises, "streak": options.streak,
        ]
    }

    // MARK: The picture behind it

    func use(backdrop name: String) async {
        do {
            try await run("await app.picture(url, false)", ["url": name + ".webp"])
            backdrop = name
            touched = true
        } catch {
            problem = "That picture couldn't be opened."
        }
    }

    /// A photo of yours, from the camera or your library.
    func use(photo data: Data?) async {
        guard let data, let image = await Photos.open(data), let small = image.jpegData(compressionQuality: 0.94) else {
            problem = "That photo couldn't be opened. Try another one."
            return
        }
        await use(small)
    }

    func use(photo image: UIImage) async { await use(photo: image.jpegData(compressionQuality: 0.95)) }

    private func use(_ jpeg: Data) async {
        problem = nil
        do {
            try await run("await app.picture(url, true)", ["url": files.keep(jpeg)])
            backdrop = nil
            touched = false
        } catch {
            problem = "That photo couldn't be opened. Try another one."
        }
    }

    // MARK: Moving it

    func resize(_ value: Double) {
        size.value = value
        tell("app.resize(\(value))")
    }

    func dropped() { tell("app.dropped()") }
    func putBack() { tell("app.reset()") }

    // MARK: The camera

    /// The camera with the words already on it, so you can line them up. False if it wouldn't open.
    func openCamera() async -> Bool {
        problem = nil
        if AVCaptureDevice.authorizationStatus(for: .video) == .notDetermined { _ = await AVCaptureDevice.requestAccess(for: .video) }
        guard AVCaptureDevice.authorizationStatus(for: .video) == .authorized else {
            problem = "The camera is off for Spot Me Bro. Turn it on in the Settings app."
            return true
        }
        guard AVCaptureDevice.default(for: .video) != nil, let count = try? await run("return await app.camera()") as? Int else { return false }
        movesWords = true
        canFlip = count > 1
        touched = false
        live = true
        return true
    }

    func closeCamera() {
        guard live else { return }
        live = false
        tell("app.closeCamera()")
    }

    func flip() async {
        do {
            try await run("await app.flip()")
        } catch {
            closeCamera()
            problem = "The camera stopped. Tap Camera to try again."
        }
    }

    func shoot() async {
        guard live, let took = try? await run("return app.shoot()") as? Bool, took else { return }
        live = false
        backdrop = nil
    }

    // MARK: The finished picture

    /// At full size, as a JPEG.
    func finished() async throws -> Data { try await picture("return await app.finished()") }
    /// Small enough to send to friends in the app.
    func small() async throws -> Data { try await picture("return await app.small()") }

    private func picture(_ script: String) async throws -> Data {
        guard let text = try await run(script) as? String, let data = Data(base64Encoded: text) else { throw Problem.said("The picture couldn't be made. Try again.") }
        return data
    }

    // MARK: Talking to the page

    @discardableResult func run(_ script: String, _ values: [String: Any] = [:]) async throws -> Any? {
        try await web.callAsyncJavaScript(script, arguments: values, in: nil, contentWorld: .page)
    }

    /// For things that happen many times a second, and don't need an answer.
    private func tell(_ script: String) {
        guard shown else { return }
        web.evaluateJavaScript(script, completionHandler: nil)
    }

    private func untilReady() async {
        guard !ready else { return }
        await withCheckedContinuation { waiting.append($0) }
    }

    fileprivate func heard(_ name: String, _ value: Any?) {
        switch name {
        case "ready":
            ready = true
            waiting.forEach { $0.resume() }
            waiting = []
        case "size":
            guard let now = value as? [String: Any], let least = now["least"] as? Double, let most = now["most"] as? Double, let value = now["value"] as? Double else { return }
            size = Size(least: least, most: most, value: value, usual: now["usual"] as? Bool ?? true)
        case "caption":
            written = value as? String ?? ""
        case "touched":
            touched = true
        case "places":
            let places = (value as? [String: [String: Double]] ?? [:]).compactMapValues { place in place["size"].map { Place(size: $0, x: place["x"] ?? 0, y: place["y"] ?? 0) } }
            Shelf.write("photo-places", places)
        case "thumbs":
            for (style, text) in value as? [String: String] ?? [:] {
                if let comma = text.firstIndex(of: ","), let data = Data(base64Encoded: String(text[text.index(after: comma)...])) { thumbs[style] = UIImage(data: data) }
            }
        default:
            break
        }
    }
}

/// Hears what the page says. The page would keep whoever listens alive, so this isn't the studio itself.
private final class StudioEars: NSObject, WKScriptMessageHandler, WKUIDelegate {
    weak var studio: Studio?

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let said = message.body as? [String: Any], let name = said["name"] as? String else { return }
        studio?.heard(name, said["value"])
    }

    /// The phone has already asked about the camera, so the page doesn't ask again.
    func webView(
        _ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
        decisionHandler: @escaping @MainActor (WKPermissionDecision) -> Void
    ) { decisionHandler(type == .camera ? .grant : .deny) }
}

/// Hands the page its own files, and the photo you picked.
private final class StudioFiles: NSObject, WKURLSchemeHandler {
    static let scheme = "spot"
    private static let types = ["html": "text/html", "js": "text/javascript", "svg": "image/svg+xml", "webp": "image/webp", "woff2": "font/woff2", "jpg": "image/jpeg"]
    private var photo: Data?
    private var count = 0

    /// Calling it localhost makes it a page the camera is allowed in.
    static func address(_ file: String) -> URL { URL(string: "\(scheme)://localhost/\(file)")! }

    /// Keeps a photo for the page to pick up. A new name each time, so it never gets an old one.
    func keep(_ jpeg: Data) -> String {
        photo = jpeg
        count += 1
        return "photo-\(count).jpg"
    }

    func webView(_ webView: WKWebView, start task: any WKURLSchemeTask) {
        let url = task.request.url ?? Self.address("")
        let folder = Bundle.main.url(forResource: "Studio", withExtension: "bundle")
        let kept = url.pathExtension == "jpg" ? photo : folder.flatMap { try? Data(contentsOf: $0.appendingPathComponent(url.lastPathComponent)) }
        guard let data = kept, let answer = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": Self.types[url.pathExtension] ?? "text/plain", "Content-Length": "\(data.count)"]) else {
            return task.didFailWithError(URLError(.fileDoesNotExist))
        }
        task.didReceive(answer)
        task.didReceive(data)
        task.didFinish()
    }

    func webView(_ webView: WKWebView, stop task: any WKURLSchemeTask) {}
}

struct StudioStage: UIViewRepresentable {
    var web: WKWebView

    func makeUIView(context: Context) -> WKWebView { web }
    func updateUIView(_ view: WKWebView, context: Context) {}
}

/// The phone's own camera, for when the one with the words on won't open.
struct PlainCamera: UIViewControllerRepresentable {
    var took: (UIImage?) -> Void

    static var there: Bool { UIImagePickerController.isSourceTypeAvailable(.camera) }

    func makeUIViewController(context: Context) -> UIImagePickerController {
        let camera = UIImagePickerController()
        camera.sourceType = .camera
        camera.delegate = context.coordinator
        return camera
    }

    func updateUIViewController(_ camera: UIImagePickerController, context: Context) {}
    func makeCoordinator() -> Answer { Answer(took: took) }

    final class Answer: NSObject, UIImagePickerControllerDelegate, UINavigationControllerDelegate {
        var took: (UIImage?) -> Void

        init(took: @escaping (UIImage?) -> Void) { self.took = took }

        func imagePickerController(_ camera: UIImagePickerController, didFinishPickingMediaWithInfo info: [UIImagePickerController.InfoKey: Any]) { took(info[.originalImage] as? UIImage) }
        func imagePickerControllerDidCancel(_ camera: UIImagePickerController) { took(nil) }
    }
}

extension API {
    /// Shares a photo with your friends. It goes as a form, like the website's.
    func share(photo jpeg: Data, title: String, caption: String, story: Bool, post: Bool) async throws {
        let edge = "spot-" + UUID().uuidString
        var form = Data()
        func add(_ name: String, _ value: Data, _ more: String = "") {
            form.append(Data("--\(edge)\r\nContent-Disposition: form-data; name=\"\(name)\"\(more)\r\n\r\n".utf8))
            form.append(value)
            form.append(Data("\r\n".utf8))
        }
        add("title", Data(title.utf8))
        add("caption", Data(caption.utf8))
        if story { add("story", Data("1".utf8)) }
        if post { add("post", Data("1".utf8)) }
        add("picture", jpeg, "; filename=\"photo.jpg\"\r\nContent-Type: image/jpeg")
        form.append(Data("--\(edge)--\r\n".utf8))
        let _: Done = try Self.read(try await bytes("POST", "/feed/share", form, type: "multipart/form-data; boundary=\(edge)"))
    }
}
