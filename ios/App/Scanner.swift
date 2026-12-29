import SwiftUI

/// The food scanner. The recognising is the website's own code, in a page that's part of the app (Scanner.bundle), with
/// the website's models, so it says the same as the website does. Your photo never leaves the phone.
@MainActor @Observable
final class Scanner {
    /// What the website says about its scanner, and the files to keep.
    struct About: Codable {
        struct File: Codable, Hashable {
            var name: String
            var version: String
            var bytes: Int
            var path: String
        }

        var foods: Int
        /// How many test photos, and how often its first guess and its first five were right.
        var photos: Int?
        var first: Double?
        var firstFive: Double?
        var files: [File]

        var megabytes: Int { Int((Double(files.reduce(0) { $0 + $1.bytes }) / 1e6).rounded()) }
    }

    /// What to log for a food it can recognise. Without a `food`, there's nothing to log and you search for it instead.
    struct Choice: Decodable {
        var name: String
        var food: String?
        var serving: String?
        var kcal: Double?
        var picture: String
    }

    struct Guess: Codable, Hashable, Identifiable {
        var label: String
        var chance: Double
        var id: String { label }
    }

    /// One look at the photo: all of it, or the part around a spot you tapped.
    struct Look: Equatable {
        /// Where you tapped, as shares of the photo.
        var spot: CGPoint?
        var food: Bool
        var guesses: [Guess]
        /// The photo in numbers, to learn from if you add something.
        var numbers: String
    }

    struct Learned: Codable, Equatable {
        var label: String
        var numbers: String
    }

    enum Busy: Equatable {
        case downloading(Double), preparing, looking, lookingCloser
    }

    static let sure = 0.5
    private static let spot = 0.45  // how much of the photo's shorter side a tap looks at
    private static let kept = 12  // guesses for each look
    private static let mostLearned = 200

    private(set) var about: About?
    private(set) var choices: [String: Choice] = [:]
    private(set) var photo: UIImage?
    private(set) var looks: [Look] = []
    private(set) var at = 0
    /// The foods you've added from this photo.
    private(set) var added: Set<String> = []
    private(set) var busy: Busy?
    private(set) var learned: [Learned] = []
    var problem: String?

    var look: Look? { looks.indices.contains(at) ? looks[at] : nil }

    /// Made when it's first needed. SwiftUI makes a new scanner each time it draws the screen it's on and only keeps
    /// the first, so making one has to cost nothing.
    @ObservationIgnored private(set) lazy var page: LocalPage = {
        let page = LocalPage("Scanner", kept: Scanner.folder)
        page.heard = { [weak self] name, _ in if name == "stopped" { self?.ready = false } }
        return page
    }()
    @ObservationIgnored private var jpeg: Data?
    @ObservationIgnored private var ready = false

    /// Picks up what's on the phone from last time.
    func open() {
        about = Shelf.read("scanner")
        learned = Shelf.read("scan-learned") ?? []
        readChoices()
    }

    // MARK: Its files

    /// Kept between updates, but not in backups, because they can be downloaded again.
    static let folder: URL = {
        var folder = URL.applicationSupportDirectory.appendingPathComponent("Scanner", isDirectory: true)
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? folder.setResourceValues(values)
        return folder
    }()

    /// The version of each file that's on the phone.
    private static var versions: [String: String] {
        get { (try? JSONDecoder().decode([String: String].self, from: Data(contentsOf: folder.appendingPathComponent("versions.json")))) ?? [:] }
        set { try? JSONEncoder().encode(newValue).write(to: folder.appendingPathComponent("versions.json"), options: .atomic) }
    }

    private var missing: [About.File] {
        let versions = Self.versions
        return (about?.files ?? []).filter { versions[$0.name] != $0.version || !FileManager.default.fileExists(atPath: Self.folder.appendingPathComponent($0.name).path()) }
    }

    /// Everything it needs is on the phone.
    var downloaded: Bool { about != nil && missing.isEmpty }

    /// Asks the website what the scanner is made of now. Without a signal it carries on with what's here.
    func check(_ api: API) async {
        guard let fresh = try? await api.scanner() else { return }
        about = fresh
        Shelf.write("scanner", fresh)
        readChoices()
    }

    private func readChoices() {
        guard let data = try? Data(contentsOf: Self.folder.appendingPathComponent("choices.json")) else { return }
        choices = (try? JSONDecoder().decode([String: Choice].self, from: data)) ?? choices
    }

    /// Gets the files that are missing or out of date, saying how far along it is.
    func download(_ api: API) async throws {
        if about == nil { about = try await api.scanner(); Shelf.write("scanner", about) }
        let files = missing
        guard !files.isEmpty else { return }
        let total = Double(files.reduce(0) { $0 + $1.bytes })
        var done = 0.0
        busy = .downloading(0)
        for file in files {
            guard let url = URL(string: file.path, relativeTo: api.server) else { throw Problem.offline }
            let before = done
            let place = try await Self.fetch(url) { [weak self] received in self?.busy = .downloading(min(1, (before + min(received, Double(file.bytes))) / total)) }
            let home = Self.folder.appendingPathComponent(file.name)
            try? FileManager.default.removeItem(at: home)
            try FileManager.default.moveItem(at: place, to: home)
            Self.versions[file.name] = file.version
            done += Double(file.bytes)
        }
        ready = false
        readChoices()
    }

    /// Downloads a file, counting as it comes.
    private static func fetch(_ url: URL, count: @escaping @MainActor (Double) -> Void) async throws -> URL {
        let (steps, tell) = AsyncStream.makeStream(of: Double.self)
        let counting = Task { for await received in steps { count(received) } }
        defer {
            tell.finish()
            counting.cancel()
        }
        let watch = Watch { tell.yield($0) }
        let session = URLSession(configuration: .ephemeral, delegate: watch, delegateQueue: nil)
        defer { session.finishTasksAndInvalidate() }
        return try await withCheckedThrowingContinuation { answer in
            watch.answer = answer
            session.downloadTask(with: URLRequest(url: url, timeoutInterval: 60)).resume()
        }
    }

    private final class Watch: NSObject, URLSessionDownloadDelegate, @unchecked Sendable {
        let count: @Sendable (Double) -> Void
        var answer: CheckedContinuation<URL, any Error>?

        init(count: @escaping @Sendable (Double) -> Void) { self.count = count }

        func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didWriteData bytes: Int64, totalBytesWritten total: Int64, totalBytesExpectedToWrite: Int64) { count(Double(total)) }

        func urlSession(_ session: URLSession, downloadTask: URLSessionDownloadTask, didFinishDownloadingTo place: URL) {
            // The phone deletes it as soon as this returns, so it's moved first.
            let safe = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            guard (downloadTask.response as? HTTPURLResponse)?.statusCode == 200, (try? FileManager.default.moveItem(at: place, to: safe)) != nil else { return finish(.failure(Problem.offline)) }
            finish(.success(safe))
        }

        func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: (any Error)?) { if error != nil { finish(.failure(Problem.offline)) } }

        private func finish(_ result: Result<URL, any Error>) {
            answer?.resume(with: result)
            answer = nil
        }
    }

    /// Gets it ready before there's a photo, if that doesn't mean a download.
    func warmUp() async {
        guard downloaded, !ready else { return }
        ready = (try? await page.run("await scanner.load()")) != nil
    }

    // MARK: Looking

    /// A new photo.
    func scan(_ data: Data?, api: API) async {
        guard busy == nil else { return }
        problem = nil
        guard let data, let image = await Photos.open(data, most: 1280), let small = image.jpegData(compressionQuality: 0.92) else {
            problem = "That photo didn't open. Try a different one, or search for the food instead."
            return
        }
        (photo, jpeg, looks, at, added) = (image, small, [], 0, [])
        await look(at: nil, api: api)
    }

    /// Looks at the whole photo, or the part around a spot.
    func look(at spot: CGPoint?, api: API) async {
        guard busy == nil, let photo, let jpeg else { return }
        problem = nil
        defer { busy = nil }
        do {
            if !downloaded { try await download(api) }
            if !ready {
                busy = .preparing
                try await page.run("await scanner.load()")
                ready = true
            }
            busy = spot == nil ? .looking : .lookingCloser
            var area: Any = NSNull()
            if let spot {
                let part = Self.around(spot, in: photo.size)
                area = ["x": part.minX, "y": part.minY, "width": part.width, "height": part.height]
            }
            let values: [String: Any] = ["photo": page.lend(jpeg), "area": area, "learned": learned.map { ["label": $0.label, "numbers": $0.numbers] }, "most": Self.kept]
            let answer = try await page.run("return await scanner.look(photo, area, learned, most)", values)
            guard let found = answer as? [String: Any], let guesses = found["guesses"] as? [[String: Any]] else { throw Problem.offline }
            let seen = Look(
                spot: spot, food: found["food"] as? Bool ?? true,
                guesses: guesses.compactMap { guess in (guess["label"] as? String).map { Guess(label: $0, chance: guess["chance"] as? Double ?? 0) } },
                numbers: found["numbers"] as? String ?? "")
            looks = spot == nil ? [seen] : Array(looks.prefix(1)) + [seen]
            at = looks.count - 1
        } catch {
            problem = "The scanner didn't load. Check your connection, then try again."
        }
    }

    /// Back from one part of the photo to all of it.
    func wholePhoto() { at = 0 }

    /// The square around a spot, kept inside the photo. The website's scanner looks at the same one.
    static func around(_ spot: CGPoint, in size: CGSize) -> CGRect {
        let side = min(size.width, size.height) * CGFloat(Self.spot)
        func inside(_ middle: CGFloat, _ most: CGFloat) -> CGFloat { min(max(0, middle - side / 2), most - side) }
        return CGRect(x: inside(spot.x * size.width, size.width), y: inside(spot.y * size.height, size.height), width: side, height: side)
    }

    // MARK: Learning from what you add

    func add(_ label: String) {
        added.insert(label)
        guard let numbers = look?.numbers, !numbers.isEmpty else { return }
        learned = Array((learned.filter { $0.numbers != numbers } + [Learned(label: label, numbers: numbers)]).suffix(Self.mostLearned))
        Shelf.write("scan-learned", learned)
    }

    func forgetLearned() {
        learned = []
        Shelf.write("scan-learned", learned)
    }

    /// The photo, to put the meal's numbers on.
    var picture: Data? { jpeg }
}

extension API {
    func scanner() async throws -> Scanner.About { try await call("GET", "/food/scanner") }
}
