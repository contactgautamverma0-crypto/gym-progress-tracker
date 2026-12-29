import SwiftUI
import WidgetKit
import WebKit
import XCTest

@testable import SpotMeBro

final class SpotTests: XCTestCase {
    private let home = """
        {"date": "2026-12-29", "user": {"username": "gautam", "bodyweight": 82},
         "streak": {"days": 6, "best": 9, "trainedToday": false, "deadline": "2027-01-01", "week": [true, false, false, false, false, false, false]},
         "plan": {"weekday": 1, "title": "Chest and triceps", "exercises": [
            {"name": "Bench press", "equipment": "barbell", "picture": null, "weight": 82.5, "reps": 8, "sets": 3, "last": {"weight": 80, "reps": 8}, "done": []},
            {"name": "Cable fly", "equipment": "other", "picture": null, "weight": null, "reps": null, "sets": 3, "last": null, "done": []}], "cardio": []},
         "week": [{"weekday": 1, "title": "Chest and triceps", "count": 2}, {"weekday": 3, "title": "Legs", "count": 5}],
         "today": [], "workouts": [], "badges": {"earned": 4, "total": 60}, "workoutCount": 12}
        """

    private func decoded() throws -> Home { try JSONDecoder().decode(Home.self, from: Data(home.utf8)) }

    // MARK: Signing in

    func testChallengeMatchesTheStandard() {
        // The example in RFC 7636, appendix B.
        let attempt = SignIn(verifier: "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk", state: "s")
        XCTAssertEqual(attempt.challenge, "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
    }

    func testOnlyTheAnswerToThisSignInCounts() {
        let attempt = SignIn(verifier: "v", state: "mine")
        XCTAssertEqual(attempt.code(from: URL(string: "spotmebro://connected?code=abc&state=mine")!), "abc")
        XCTAssertNil(attempt.code(from: URL(string: "spotmebro://connected?code=abc&state=other")!))
        XCTAssertNil(attempt.code(from: URL(string: "https://connected?code=abc&state=mine")!))
        XCTAssertNotEqual(SignIn().verifier, SignIn().verifier)
        XCTAssertEqual(SignIn().challenge.count, 43)
    }

    func testTheSignInPage() {
        let page = SignIn(verifier: "v", state: "mine").page(URL(string: "https://example.com")!)
        XCTAssertEqual(page.path(), "/app/connect")
        XCTAssertTrue(page.query()!.contains("state=mine"))
    }

    // MARK: Days

    func testDays() {
        XCTAssertEqual(Day.weekday(Day.date("2026-12-28")), 0)
        XCTAssertEqual(Day.weekday(Day.date("2027-01-03")), 6)
        XCTAssertEqual(Day.text(Day.date("2026-03-09")), "2026-03-09")
        XCTAssertEqual(Day.words("2026-12-29", now: Day.date("2026-12-29")), "Today")
        XCTAssertEqual(Day.words("2026-12-31", now: Day.date("2027-01-01")), "Yesterday")
        XCTAssertEqual(Day.inWords("2026-12-31", now: Day.date("2027-01-01")), "yesterday")
        XCTAssertEqual(Day.inWords("2026-12-29", now: Day.date("2027-01-01")).prefix(3), "Tue")
        XCTAssertEqual(Day.add(3, to: "2026-12-30"), "2027-01-02")
        XCTAssertEqual(Day.add(-7, to: "2027-01-03"), "2026-12-27")
    }

    func testNumbers() {
        XCTAssertEqual(82.5.plain, "82.5")
        XCTAssertEqual(80.0.plain, "80")
        XCTAssertEqual(1000.0.plain, "1000")
        XCTAssertEqual(plural(1, "set"), "1 set")
    }

    // MARK: Logging

    func testASetShowsBeforeItsSent() throws {
        var home = try decoded()
        let item = SetToSend(exercise: "bench press", day: "2026-12-29", weight: 85, reps: 6, drops: [Lifted(weight: 60, reps: 8)])
        Gym.add(item, to: &home)
        XCTAssertEqual(home.today.first?.sets.map(\.weight), [85, 60])
        XCTAssertEqual(home.plan?.exercises[0].done.count, 2)
        XCTAssertEqual(home.plan?.done, 1)
        XCTAssertTrue(home.streak.trainedToday && home.streak.week[1])
        XCTAssertTrue(home.today[0].sets.allSatisfy { $0.id < 0 })
        Gym.add(item, to: &home)
        XCTAssertEqual(home.today[0].sets.count, 2, "the same set isn't shown twice")
        Gym.add(SetToSend(exercise: "Row", day: "2026-12-28", weight: 50, reps: 5), to: &home)
        XCTAssertEqual(home.today.count, 1, "yesterday's set isn't today's")
        Gym.add(SetToSend(exercise: "Row", day: "2026-12-29", weight: 50, reps: 5, drops: [Lifted(weight: 40, reps: 5)], sets: 3), to: &home)
        XCTAssertEqual(home.today.last?.sets.map(\.weight), [50, 40, 50, 40, 50, 40])
        XCTAssertEqual(Set(home.today.flatMap(\.sets).map(\.id)).count, 8, "every set has its own number")
    }

    @MainActor func testWithNoSignalTheSetWaits() async {
        Shelf.empty()
        let gym = Gym(server: URL(string: "http://localhost:1")!, key: "nope")
        await gym.log(SetToSend(exercise: "Row", day: Day.text(), weight: 50, reps: 5))
        XCTAssertEqual(gym.outbox.count, 1)
        XCTAssertNotNil(gym.started)
        let again = Gym(server: URL(string: "http://localhost:1")!, key: "nope")
        XCTAssertEqual(again.outbox.map(\.exercise), ["Row"], "it's still there after the app closes")
        XCTAssertEqual(again.outbox, gym.outbox, "and has the same id, so it can only be logged once")
        Shelf.empty()
    }

    // MARK: Finding an exercise

    func testSearch() {
        func item(_ name: String, _ group: String, words: String = "", yours: Bool = false) -> Exercise {
            Exercise(name: name, equipment: "barbell", group: group, words: words, yours: yours)
        }
        let all = [item("Incline bench press", "Chest", yours: true), item("Bench press", "Chest", words: "flat bench"), item("Barbell row", "Back")]
        XCTAssertEqual(ExercisesView.matching(all, "bench", group: nil).map(\.name), ["Bench press", "Incline bench press"])
        XCTAssertEqual(ExercisesView.matching(all, "press inc", group: nil).map(\.name), ["Incline bench press"])
        XCTAssertEqual(ExercisesView.matching(all, "", group: "Yours").count, 1)
        XCTAssertEqual(ExercisesView.matching(all, "zzz", group: nil).count, 0)
    }

    func testNarrowingDown() {
        func item(_ name: String, _ kind: String, _ areas: [String], _ helps: [String] = []) -> Exercise {
            Exercise(name: name, equipment: "other", group: "", words: "", yours: false, kind: kind, areas: areas, helps: helps)
        }
        let all = [item("Dip", "bodyweight", ["triceps"], ["chest"]), item("Fly", "cable", ["chest"]), item("Row", "cable", ["back"])]
        var filter = ExercisesView.Filter(muscle: "chest")
        XCTAssertEqual(filter.narrowed(all).map(\.name), ["Fly", "Dip"], "the ones it's for come first")
        filter.kinds = ["bodyweight"]
        XCTAssertEqual(filter.narrowed(all).map(\.name), ["Dip"])
        XCTAssertEqual(ExercisesView.Filter().narrowed(all).count, 3)
        XCTAssertEqual(filter.name, "Chest")
    }

    // MARK: Drawing

    func testReadingAnSVG() {
        let square = Path(svg: "M10 10H30V30H10ZM50,50 60,50 60,60Z")
        XCTAssertEqual(square.boundingRect, CGRect(x: 10, y: 10, width: 50, height: 50))
        XCTAssertTrue(square.contains(CGPoint(x: 20, y: 20)))
        XCTAssertFalse(square.contains(CGPoint(x: 40, y: 20)))
        XCTAssertEqual(Path(svg: "M0 0C0 10 10 10 10 0Q15 -5.5 20 0Z").boundingRect.maxX, 20)
    }

    func testTheBody() {
        let body = BodyDrawing.shared
        XCTAssertEqual(body.box, CGRect(x: 44, y: 88, width: 640, height: 1262))
        XCTAssertEqual(Set(body.front.areas.keys).union(body.back.areas.keys), Set(ExercisesView.Filter.muscles.map(\.0)))
        for (front, side) in [(true, body.front), (false, body.back)] {
            for (name, path) in side.areas {
                XCTAssertFalse(path.isEmpty, name)
                XCTAssertTrue(body.box.insetBy(dx: -2, dy: -2).contains(path.boundingRect), name)
            }
            XCTAssertNil(body.area(at: CGPoint(x: 60, y: 100), front: front))
        }
        XCTAssertEqual(body.area(at: CGPoint(x: 300, y: 370), front: true), "chest")
        XCTAssertEqual(body.area(at: CGPoint(x: 300, y: 780), front: true), "quads")
    }

    @MainActor func testDrawTheMedals() throws {
        func badge(_ shape: String, _ group: String, _ tier: Int, _ emblem: String, _ label: String, _ unit: String, earned: Bool, percent: Double = 100) -> Badge {
            Badge(
                id: "\(shape)\(tier)\(earned)", group: group, name: "", requirement: "", tier: tier, metal: "", shape: shape, emblem: emblem, label: label, unit: unit,
                earned: earned ? "2026-12-01" : nil, percent: percent, note: "", needsBodyweight: false)
        }
        let kinds: [(String, String, Int, String, String, String)] = [
            ("coin", "showing-up", 1, "dumbbell", "10", ""), ("octagon", "showing-up", 2, "calendar", "26", "wk"), ("hexagon", "showing-up", 3, "flame", "100", "days"),
            ("burst", "records", 4, "trophy", "10", "pr"), ("plate", "plates", 3, "", "140", "kg"), ("shield", "bodyweight", 3, "user", "2×", "bw"), ("tile", "work", 2, "", "50", "tonnes"),
            ("burst", "records", 2, "trophy", "", ""),
        ]
        let earned = kinds.map { badge($0.0, $0.1, $0.2, $0.3, $0.4, $0.5, earned: true) }
        let locked = kinds.map { badge($0.0, $0.1, $0.2, $0.3, $0.4, $0.5, earned: false, percent: 55) }
        let rows = VStack(spacing: 14) {
            HStack(spacing: 14) { ForEach(earned) { Medal(badge: $0, size: 90) } }
            HStack(spacing: 14) { ForEach(locked) { Medal(badge: $0, size: 90) } }
            HStack(spacing: 14) { ForEach(earned) { Medal(badge: $0, size: 50) } }
            HStack(spacing: 30) {
                BodyMap(front: true, levels: ["chest": 4, "biceps": 2, "quads": 1]).frame(width: 150)
                BodyMap(front: false, levels: ["back": 4, "glutes": 3]).frame(width: 150)
                VStack {
                    Barbell(plates: Plates(182.5)!).frame(width: 380)
                    Barbell(plates: Plates(20)!).frame(width: 380)
                }
            }
        }
        .padding(24).background(Theme.background)
        try keep(rows, "21-medals")
    }

    @MainActor private func keep(_ view: some View, _ name: String) throws {
        let renderer = ImageRenderer(content: view)
        renderer.scale = 2
        let shot = XCTAttachment(image: try XCTUnwrap(renderer.uiImage))
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    // MARK: Sums

    func testPlates() {
        XCTAssertEqual(Plates(117.5)?.side, [25, 20, 2.5, 1.25])
        XCTAssertEqual(Plates(117.5)?.words, "Each side: 25 + 20 + 2.5 + 1.25 kg.")
        XCTAssertEqual(Plates(20)?.words, "Just the 20 kg bar.")
        XCTAssertEqual(Plates(15)?.words, "Lighter than the 20 kg bar.")
        XCTAssertEqual(Plates(100.1)?.words, "Each side: 25 + 15 kg (nearest load 100 kg).")
        XCTAssertNil(Plates(-1))
        XCTAssertNil(Plates(.nan))
    }

    func testCropping() {
        // A 400 by 200 photo behind a 100 by 100 frame, so half as big fits it from top to bottom.
        let image = CGSize(width: 400, height: 200), frame = CGSize(width: 100, height: 100)
        let still = CropView.kept(.zero, .zero, 1, 0.5, image, frame)
        XCTAssertEqual(CropView.part(still, 0.5, image, frame), CGRect(x: 100, y: 0, width: 200, height: 200))
        let dragged = CropView.kept(.zero, CGSize(width: 900, height: 900), 1, 0.5, image, frame)
        XCTAssertEqual(CropView.part(dragged, 0.5, image, frame), CGRect(x: 0, y: 0, width: 200, height: 200), "it stops at the photo's edge")
        let near = CropView.kept(.zero, .zero, 2, 0.5, image, frame)
        XCTAssertEqual(CropView.part(near, 0.5, image, frame), CGRect(x: 150, y: 50, width: 100, height: 100))
        XCTAssertEqual(CropView.kept(.zero, .zero, 0.2, 0.5, image, frame).zoom, 1)
    }

    func testAPictureSmallEnoughToSend() async throws {
        let noisy = UIGraphicsImageRenderer(size: CGSize(width: 900, height: 900)).image { context in
            for x in 0..<90 {
                for y in 0..<90 {
                    UIColor(hue: .random(in: 0...1), saturation: 1, brightness: 1, alpha: 1).setFill()
                    context.fill(CGRect(x: x * 10, y: y * 10, width: 10, height: 10))
                }
            }
        }
        let made = await Photos.jpeg(noisy, part: CGRect(x: 0, y: 0, width: 900, height: 450), width: 1280, ratio: 2, most: 120 * 1024)
        let data = try XCTUnwrap(made)
        XCTAssertLessThanOrEqual(data.count, 120 * 1024)
        let drawn = try XCTUnwrap(UIImage(data: data)?.cgImage)
        XCTAssertEqual(drawn.width, drawn.height * 2)
    }

    // MARK: Food

    func testTheTimeForEachMeal() {
        func at(_ hour: Int, _ minute: Int = 0) -> String { MealName.now(Calendar.current.date(from: DateComponents(year: 2026, month: 12, day: 29, hour: hour, minute: minute))!) }
        XCTAssertEqual([at(7), at(10, 29), at(10, 30), at(14), at(15), at(19), at(22)], ["breakfast", "breakfast", "lunch", "lunch", "snacks", "dinner", "snacks"])
    }

    func testNutrients() {
        let fibre = Nutrient(key: "fibre", name: "Fibre", unit: "g", group: "macro", daily: 28, decimals: 1, amount: 2.62)
        XCTAssertEqual(fibre.words, "2.6")
        XCTAssertEqual(fibre.times(1.5).words, "3.9")
        XCTAssertEqual(Nutrient(key: "c", name: "", unit: "mg", group: "fat", daily: 300, decimals: 0, amount: nil).times(3).words, "–")
        XCTAssertEqual(Nutrient(key: "kcal", name: "", unit: "kcal", group: "energy", daily: nil, decimals: 0, amount: 1234.4).words, "1,234")
    }

    // MARK: Photos

    /// The website's drawing code, running in the app's own page.
    @MainActor func testThePhotoStudio() async throws {
        let workout = """
            {"photo": {"day": "2026-12-28", "date": "Mon 28 Dec 2026", "title": "Full body", "name": "gautam", "sets": 9, "streak": 68, "minutes": 62,
              "exercises": [{"name": "Deadlift", "sets": 3, "best": "157.5 kg × 5"}, {"name": "Overhead press", "sets": 3, "best": "47.5 kg × 5"}, {"name": "Dumbbell row", "sets": 3, "best": "30 kg × 12"}],
              "top": {"name": "Deadlift", "best": "157.5 kg × 5"}, "records": [{"name": "Deadlift", "best": "157.5 kg × 5"}],
              "areas": {"main": ["back", "shoulders", "glutes"], "helped": ["biceps", "triceps", "hamstrings"]}},
             "choices": [{"value": "2026-12-28", "label": "Yesterday"}], "chosen": "2026-12-28"}
            """
        let studio = Studio()
        let window = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.keyWindow }.first)
        window.addSubview(studio.page.web)
        defer { studio.page.web.removeFromSuperview() }
        try await studio.show(.workout, Data(workout.utf8))
        XCTAssertEqual(studio.options.title, "Full body")
        XCTAssertEqual(studio.options.minutes, 62)
        XCTAssertTrue(studio.written.hasPrefix("Full body done. 9 sets in 62 minutes. New PR: deadlift 157.5 kg × 5. Day 68 of my streak."), studio.written)

        var drawn: [UIImage] = []
        for style in studio.styles {
            studio.options.style = style.id
            studio.draw()
            let jpeg = try await studio.finished()
            let image = try XCTUnwrap(UIImage(data: jpeg), style.name)
            XCTAssertEqual(image.size, CGSize(width: 1080, height: 1350), style.name)
            drawn.append(image)
        }
        XCTAssertEqual(Set(drawn.compactMap { $0.jpegData(compressionQuality: 0.5) }).count, studio.styles.count, "each style looks different")
        try keep(HStack(spacing: 8) { ForEach(drawn.indices, id: \.self) { Image(uiImage: drawn[$0]).resizable().frame(width: 200, height: 250) } }.padding(12).background(Color.gray), "22-styles")

        studio.options.shape = "story"
        studio.options.look = "film"
        studio.draw()
        let tall = try await studio.finished()
        XCTAssertEqual(UIImage(data: tall)?.size, CGSize(width: 1080, height: 1920))
        let small = try await studio.small()
        XCTAssertLessThanOrEqual(small.count, 200 * 1024)
        XCTAssertEqual(UIImage(data: small)?.size, CGSize(width: 900, height: 1600))

        // Your own photo goes behind it, and can be moved.
        let photo = UIGraphicsImageRenderer(size: CGSize(width: 600, height: 400)).image { context in
            UIColor.orange.setFill()
            context.fill(CGRect(x: 0, y: 0, width: 600, height: 400))
        }
        await studio.use(photo: photo)
        XCTAssertNil(studio.problem)
        XCTAssertNil(studio.backdrop)
        studio.movesWords = false
        studio.resize(2)
        studio.dropped()
        _ = try await studio.finished()
        XCTAssertEqual(studio.size, Studio.Size(least: 1, most: 4, value: 2, usual: false))

        let allowed = try await studio.run("return window.isSecureContext && Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia)") as? Bool
        XCTAssertEqual(allowed, true, "the camera only opens in a page the phone trusts")
    }

    func testSharingAPhotoAsAForm() async throws {
        // Nothing's listening, so this only checks it gets as far as sending.
        let api = API(server: URL(string: "http://localhost:1")!, key: "nope")
        do {
            try await api.share(photo: Data([1, 2, 3]), title: "Leg day", caption: "Héllo \"quads\"", story: true, post: false)
            XCTFail("there's no website there")
        } catch {
            XCTAssertEqual(error as? Problem, .offline)
        }
    }

    // MARK: Scanning food

    func testLookingAroundASpot() {
        let size = CGSize(width: 1000, height: 600)
        XCTAssertEqual(Scanner.around(CGPoint(x: 0.5, y: 0.5), in: size), CGRect(x: 365, y: 165, width: 270, height: 270))
        XCTAssertEqual(Scanner.around(CGPoint(x: 0, y: 1), in: size), CGRect(x: 0, y: 330, width: 270, height: 270), "it stays inside the photo")
    }

    /// Downloads the real scanner from the test copy of the website, and names a photo of an apple.
    // TEMPORARY: says which part of the scanner doesn't load
    @MainActor func testTheScannerParts() async throws {
        let settings = ProcessInfo.processInfo.environment
        guard let server = settings["SPOT_SERVER"].flatMap(URL.init(string:)), let key = settings["SPOT_KEY"] else { throw XCTSkip("Needs a test copy of the website.") }
        let api = API(server: server, key: key), scanner = Scanner()
        let window = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.keyWindow }.first)
        window.addSubview(scanner.page.web)
        defer { scanner.page.web.removeFromSuperview() }
        scanner.open()
        await scanner.check(api)
        do { try await scanner.download(api) } catch { print("PARTS download \(error)") }
        for file in scanner.about?.files ?? [] {
            let size = (try? FileManager.default.attributesOfItem(atPath: Scanner.folder.appendingPathComponent(file.name).path())[.size]) ?? "none"
            print("PARTS file \(file.name) \(file.version) to download \(file.bytes) on the phone \(size)")
        }
        let script = """
            const out = [], at = (name) => new URL(name, location.href).href;
            const step = async (name, make) => { try { out.push("PARTS " + name + ": " + await make()); } catch (e) { out.push("PARTS " + name + " FAILED: " + e); } };
            await step("origin", () => location.origin + " and " + new URL("x", location.href).origin);
            await step("safe", () => isSecureContext + " " + self.crossOriginIsolated + " " + navigator.userAgent);
            await step("wasm", async () => { const r = await fetch(at("ort-wasm-simd-threaded.wasm")), b = new Uint8Array(await r.arrayBuffer()); return r.status + " " + r.type + " " + r.headers.get("content-type") + " " + b.length + " " + Array.from(b.slice(0, 4)); });
            await step("mjs", async () => (await (await fetch(at("ort-wasm-simd-threaded.mjs"))).text()).length);
            await step("blob", async () => { const u = URL.createObjectURL(new Blob(["export default 7"], { type: "text/javascript" })); return u + " " + (await import(u)).default; });
            await step("import mjs", async () => Object.keys(await import(at("ort-wasm-simd-threaded.mjs"))).join());
            await step("import ort", async () => Object.keys(await import(at("ort.wasm.min.mjs"))).length);
            await step("compile", async () => String(await WebAssembly.compile(await (await fetch(at("ort-wasm-simd-threaded.wasm"))).arrayBuffer())));
            await step("stream", async () => String(await WebAssembly.compileStreaming(fetch(at("ort-wasm-simd-threaded.wasm")))));
            await step("load", async () => { const t = performance.now(); await scanner.load(); return Math.round(performance.now() - t) + " ms"; });
            return out.join("\\n");
            """
        do { print(try await scanner.page.run(script) ?? "PARTS nothing") } catch { print("PARTS stopped: \(scanner.page.trouble ?? "")") }
        // What the website's own page gets in Safari
        let safari = WKWebView(frame: CGRect(x: 0, y: 0, width: 300, height: 300))
        window.addSubview(safari)
        defer { safari.removeFromSuperview() }
        safari.load(URLRequest(url: server.appendingPathComponent("privacy")))
        try await Task.sleep(for: .seconds(6))
        let web = """
            const out = [];
            for (const path of ["/old-engine", "/runtime/ort/ort-wasm-simd-threaded.wasm"]) {
              const r = await fetch(path), b = new Uint8Array(await r.arrayBuffer());
              out.push("PARTS safari " + path + " " + r.status + " " + r.headers.get("content-disposition") + " " + b.length + " " + Array.from(b.slice(0, 4)));
            }
            return out.join("\\n");
            """
        do { print(try await safari.callAsyncJavaScript(web, contentWorld: .page) ?? "PARTS nothing") } catch { print("PARTS safari \(error)") }
    }

    @MainActor func testTheScanner() async throws {
        let settings = ProcessInfo.processInfo.environment
        guard let server = settings["SPOT_SERVER"].flatMap(URL.init(string:)), let key = settings["SPOT_KEY"] else { throw XCTSkip("Needs a test copy of the website.") }
        Shelf.empty()
        try? FileManager.default.removeItem(at: Scanner.folder.appendingPathComponent("versions.json"))
        let api = API(server: server, key: key), scanner = Scanner()
        let window = try XCTUnwrap(UIApplication.shared.connectedScenes.compactMap { ($0 as? UIWindowScene)?.keyWindow }.first)
        window.addSubview(scanner.page.web)
        defer { scanner.page.web.removeFromSuperview() }
        scanner.open()
        await scanner.check(api)
        XCTAssertEqual(scanner.about?.foods, 700)
        XCTAssertFalse(scanner.downloaded)
        let (photo, _) = try await URLSession.shared.data(from: XCTUnwrap(URL(string: "/static/img/meals/apple.webp", relativeTo: server)))
        await scanner.scan(photo, api: api)
        XCTAssertNil(scanner.problem, scanner.page.trouble ?? "")
        XCTAssertNil(scanner.busy)
        XCTAssertTrue(scanner.downloaded)
        let look = try XCTUnwrap(scanner.look)
        XCTAssertTrue(look.food)
        XCTAssertEqual(look.guesses.count, 12)
        XCTAssertEqual(look.guesses.first?.label, "apple")
        XCTAssertNotNil(scanner.choices["apple"]?.food)

        // Adding it makes the same food surer next time.
        scanner.add("apple")
        XCTAssertEqual(scanner.added, ["apple"])
        let before = try XCTUnwrap(look.guesses.first?.chance)
        await scanner.look(at: nil, api: api)
        XCTAssertGreaterThan(try XCTUnwrap(scanner.look?.guesses.first?.chance), before)
        await scanner.look(at: CGPoint(x: 0.4, y: 0.6), api: api)
        XCTAssertEqual(scanner.looks.count, 2)
        scanner.wholePhoto()
        XCTAssertNil(scanner.look?.spot)
        let again = Scanner()
        again.open()
        XCTAssertEqual(again.learned.map(\.label), ["apple"], "it still knows next time")
        XCTAssertTrue(again.downloaded)
        scanner.forgetLearned()
        again.open()
        XCTAssertEqual(again.learned, [])
        Shelf.empty()
    }

    // MARK: Friends

    func testNamingPeople() {
        XCTAssertEqual(listed(["Ana"]), "Ana")
        XCTAssertEqual(listed(["Ana", "Ben"]), "Ana and Ben")
        XCTAssertEqual(listed(["Ana", "Ben", "Cy", "Di"]), "Ana, Ben, Cy and Di")
        XCTAssertEqual(listed(["Ana", "Ben", "Cy", "Di", "Ed"]), "Ana, Ben, Cy and 2 more")
    }

    /// With no signal a reaction goes back to how it was, and a record waits to be shared.
    @MainActor func testFriendsWithNoSignal() async throws {
        Shelf.empty()
        let person = Person(username: "ana", plate: "20", letter: "A", demo: false)
        let post = Post(
            id: 1, person: person, yours: false, story: false, title: "", caption: "", when: "", width: 0, height: 0, records: [], counts: ["fire": 2, "clap": 1], mine: "clap", comments: 0, seen: false)
        let home = FeedHome(state: "on", age: 16, friends: ["ana"], rivals: [], more: 0, waiting: [], stories: [], posts: [post], news: 0, newsLine: "")
        Shelf.write("feed-home", home)
        let gym = Gym(server: URL(string: "http://localhost:1")!, key: "nope"), social = Social(gym: gym)
        XCTAssertTrue(social.on)
        await social.react(.fire, to: post)
        XCTAssertEqual(social.now(post), post)
        XCTAssertEqual(gym.banner?.kind, .problem)

        let answer = SetAnswer(exercise: "Bench press", lift: 7, sets: 1, max: 100, record: true, badges: [], streak: 1)
        social.got(answer, SetToSend(exercise: "Bench press", day: Day.add(-1, to: Day.text()), weight: 90, reps: 3))
        XCTAssertTrue(social.todaysOffers.isEmpty, "an old workout's record isn't news")
        social.got(answer, SetToSend(exercise: "Bench press", day: Day.text(), weight: 90, reps: 3))
        social.got(answer, SetToSend(exercise: "Bench press", day: Day.text(), weight: 92.5, reps: 3))
        XCTAssertEqual(social.todaysOffers.map(\.words), ["92.5 kg × 3"], "only the latest on each lift")
        await social.shareOffers()
        XCTAssertEqual(social.todaysOffers.count, 1, "it's still there to try again")
        social.skipOffers()
        XCTAssertEqual(Social(gym: gym).offers, [])
        Shelf.empty()
    }

    // MARK: What the website sends

    /// Every address, against a real copy of the website. A name that's changed on one side only shows up here.
    func testTheAppUnderstandsTheWebsite() async throws {
        let settings = ProcessInfo.processInfo.environment
        guard let server = settings["SPOT_SERVER"].flatMap(URL.init(string:)), let key = settings["SPOT_KEY"] else { throw XCTSkip("Needs a test copy of the website.") }
        let api = API(server: server, key: key)
        let home = try await api.home()
        XCTAssertNotNil(home.nextBadge)
        XCTAssertNotNil(home.muscles)
        XCTAssertEqual(home.volume?.bars.count, 8)
        _ = try await api.exercises()
        _ = try await api.cardio()
        _ = try await api.plan()
        let guide = try await api.guide("Bench press")
        XCTAssertFalse(try XCTUnwrap(guide.related).isEmpty)
        let lifts = try await api.lifts()
        let lift = try await api.lift(try XCTUnwrap(lifts.first).id)
        XCTAssertFalse(lift.workouts.isEmpty)
        let workout = try await api.workout(lift.workouts[0].day)
        XCTAssertFalse(workout.exercises.isEmpty)
        let older = try await api.workouts(before: lift.workouts[0].day)
        XCTAssertFalse(older.isEmpty)
        let food = try await api.food(nil)
        XCTAssertEqual(food.meals.map(\.key), MealName.all.map(\.0))
        let hits = try await api.foods(matching: "chicken & rice+")
        XCTAssertFalse(hits.isEmpty)
        let everyday = try await api.foods(matching: "")
        let item = try await api.foodItem(everyday[0].food, dish: everyday[0].dish)
        XCTAssertTrue(item.portions.indices.contains(item.portion))
        let ideas = try await api.mealIdeas()
        XCTAssertGreaterThan(ideas.ideas.count, 20)
        let badges = try await api.badges()
        XCTAssertEqual(badges.all.count, badges.total)
        for badge in badges.all { XCTAssertTrue(badge.emblem.isEmpty ? !badge.label.isEmpty : Medal.emblems[badge.emblem] != nil, "no picture for \(badge.name)") }
        let streak = try await api.streak()
        XCTAssertTrue(streak.calendar.allSatisfy { $0.count == 7 })
        _ = try await api.averages()
        let me = try await api.me()
        XCTAssertEqual(me.choices.activity.isEmpty, false)
        let friends = try await api.friends()
        XCTAssertEqual(friends.mine.map(\.person.username), ["marcus", "sofia"])
        let feed = try await api.feedHome()
        XCTAssertEqual(feed.state, "on")
        XCTAssertFalse(feed.stories.isEmpty)
        let page = try await api.feed(by: nil, before: nil)
        let talk = try await api.post(try XCTUnwrap(page.posts.first).id)
        XCTAssertEqual(talk.post.id, page.posts[0].id)
        let marcus = try await api.profile("marcus")
        let versus = try XCTUnwrap(marcus.versus)
        XCTAssertTrue(versus.duels.indices.contains(versus.chartFirst))
        XCTAssertEqual(versus.days.count, 14)
        let mine = try await api.profile(home.user.username)
        XCTAssertNil(mine.versus)
        let sets = try await api.bytes("GET", "/export/sets.csv")
        XCTAssertTrue(String(decoding: sets, as: UTF8.self).contains("Bench press"))
    }

    // MARK: The plan

    func testDraggingADay() {
        XCTAssertEqual(WeekPlan.order(moving: [0], to: 3), [1, 2, 0, 3, 4, 5, 6], "Monday's workout to Wednesday")
        XCTAssertEqual(WeekPlan.order(moving: [6], to: 0), [6, 0, 1, 2, 3, 4, 5])
        XCTAssertEqual(WeekPlan.order(moving: [2], to: 2), Array(0..<7))
        XCTAssertEqual(WeekPlan.order(moving: [0], to: 7), [1, 2, 3, 4, 5, 6, 0])
    }

    // MARK: Widgets

    func testTheWidgetIsRightEachDay() throws {
        let home = try decoded()
        let tuesday = Glance(home, on: Day.date("2026-12-29"))
        XCTAssertEqual([tuesday.title, tuesday.next], ["Chest and triceps", "Bench press"])
        XCTAssertEqual(tuesday.streak, 6)
        XCTAssertNil(Glance(home, on: Day.date("2026-12-30")).title, "a rest day")
        let thursday = Glance(home, on: Day.date("2026-12-31"))
        XCTAssertEqual(thursday.title, "Legs")
        XCTAssertEqual([thursday.done, thursday.total], [0, 5])
        XCTAssertEqual(thursday.week, home.streak.week)
        XCTAssertEqual(Glance(home, on: Day.date("2027-01-01")).streak, 6)
        let late = Glance(home, on: Day.date("2027-01-04"))
        XCTAssertEqual(late.streak, 0, "the last day to train has gone")
        XCTAssertEqual(late.week, Array(repeating: false, count: 7), "a new week")
        XCTAssertFalse(Glance(nil, on: .now).signedIn)
    }

    @MainActor func testDrawTheWidgets() throws {
        let small = CGSize(width: 170, height: 170), wide = CGSize(width: 364, height: 170)
        func drawn(_ view: some View, _ size: CGSize) -> some View {
            view.padding(16).frame(width: size.width, height: size.height)
                .background(Theme.background, in: .rect(cornerRadius: 24))
        }
        let all = VStack(spacing: 18) {
            HStack(spacing: 24) {
                drawn(TodayGlance(glance: .sample, family: .systemSmall), small)
                drawn(StreakGlance(glance: .sample, family: .systemSmall), small)
            }
            drawn(TodayGlance(glance: .sample, family: .systemMedium), wide)
            drawn(TodayGlance(glance: Glance(nil, on: .now), family: .systemMedium), wide)
        }
        .padding(24).background(Color.gray)
        let renderer = ImageRenderer(content: all)
        renderer.scale = 3
        let shot = XCTAttachment(image: try XCTUnwrap(renderer.uiImage))
        shot.name = "20-widgets"
        shot.lifetime = .keepAlways
        add(shot)
    }

    // MARK: Resting

    @MainActor func testRest() {
        let rest = Rest(), start = Date(timeIntervalSince1970: 1_000_000)
        rest.length = 90
        rest.start(after: "Row", now: start)
        XCTAssertEqual(rest.running?.ends, start.addingTimeInterval(90))
        rest.add(30, now: start)
        XCTAssertEqual(rest.running?.ends, start.addingTimeInterval(120))
        XCTAssertEqual(rest.rested(now: start.addingTimeInterval(100)), 100)
        rest.next(now: start.addingTimeInterval(100))
        XCTAssertNil(rest.running)
        XCTAssertEqual(rest.rested(now: start.addingTimeInterval(130)), 100, "the rest was 100 seconds, then you were lifting")
        XCTAssertNil(rest.rested(now: start.addingTimeInterval(9000)))
    }
}
