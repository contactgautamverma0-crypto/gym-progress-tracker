import ImageIO
import SwiftUI

/// Pictures from the website. Once one has been drawn it's kept ready, and the phone keeps the files.
@MainActor
final class Pictures {
    static let shared = Pictures()

    private let ready = NSCache<NSString, UIImage>()
    private var going: [String: Task<UIImage?, Never>] = [:]
    private let files = URLCache(memoryCapacity: 4 << 20, diskCapacity: 200 << 20)
    private let session: URLSession

    init() {
        ready.totalCostLimit = 90 << 20
        let settings = URLSessionConfiguration.default
        settings.urlCache = files
        // An address changes whenever its picture does, so a kept one is always the right one.
        settings.requestCachePolicy = .returnCacheDataElseLoad
        settings.httpShouldSetCookies = false
        session = URLSession(configuration: settings)
    }

    func kept(_ path: String, _ pixels: Int) -> UIImage? { ready.object(forKey: "\(pixels) \(path)" as NSString) }

    func load(_ path: String, _ pixels: Int, api: API) async -> UIImage? {
        let name = "\(pixels) \(path)"
        if let image = kept(path, pixels) { return image }
        if let task = going[name] { return await task.value }
        guard let url = api.picture(path) else { return nil }
        var request = URLRequest(url: url)
        // People's own pictures are only for their friends, so those need your key.
        if path.hasPrefix("/api/"), let key = api.key { request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization") }
        let task = Task { [session, request] () -> UIImage? in
            guard let (data, answer) = try? await session.data(for: request), (answer as? HTTPURLResponse)?.statusCode == 200 else { return nil }
            return await Self.draw(data, pixels)
        }
        going[name] = task
        let image = await task.value
        going[name] = nil
        if let image {
            let size = image.size.width * image.scale * image.size.height * image.scale
            ready.setObject(image, forKey: name as NSString, cost: Int(size) * 4)
        }
        return image
    }

    /// Signing out leaves nothing behind.
    func forget() {
        ready.removeAllObjects()
        files.removeAllCachedResponses()
    }

    /// Gets it ready to show away from the screen's own work, and no bigger than it's shown.
    nonisolated private static func draw(_ data: Data, _ pixels: Int) async -> UIImage? {
        await Task.detached(priority: .userInitiated) {
            let source = CGImageSourceCreateWithData(data as CFData, [kCGImageSourceShouldCache: false] as CFDictionary)
            let settings: [CFString: Any] = [
                kCGImageSourceCreateThumbnailFromImageAlways: true,
                kCGImageSourceShouldCacheImmediately: true,
                kCGImageSourceCreateThumbnailWithTransform: true,
                kCGImageSourceThumbnailMaxPixelSize: pixels,
            ]
            guard let source, let image = CGImageSourceCreateThumbnailAtIndex(source, 0, settings as CFDictionary) else { return nil }
            return UIImage(cgImage: image)
        }.value
    }
}

/// A picture from the website. It fades in the first time, and is there straight away after that.
struct Picture<Empty: View>: View {
    @Environment(Gym.self) private var gym
    @Environment(\.displayScale) private var scale
    var path: String?
    /// The longest side it's shown at, so it isn't kept any bigger.
    var size: CGFloat
    var fit = false
    @ViewBuilder var empty: Empty
    @State private var image: UIImage?

    private var pixels: Int { Int(size * scale) }

    var body: some View {
        let shown = image ?? path.flatMap { Pictures.shared.kept($0, pixels) }
        Group {
            if fit {
                ZStack { if let shown { Image(uiImage: shown).resizable().scaledToFit() } else { empty } }
            } else {
                // Laid over a clear space, so a wide picture fills what it's given and can't push the page wider.
                Color.clear.overlay { if let shown { Image(uiImage: shown).resizable().scaledToFill() } else { empty } }
            }
        }
        .allowsHitTesting(false)
        .task(id: path) {
            image = path.flatMap { Pictures.shared.kept($0, pixels) }
            guard image == nil, let path else { return }
            let found = await Pictures.shared.load(path, pixels, api: gym.api)
            withAnimation(.easeOut(duration: 0.18)) { image = found }
        }
    }
}

/// Someone's picture, or a round plate in their colour with the first letter of their name.
struct FaceView: View {
    var name: String
    var picture: String?
    var plate: String?
    var letter: String?
    var size: CGFloat = 40

    var body: some View {
        Picture(path: picture, size: size) {
            ZStack {
                Plate.colour(plate ?? "20")
                Circle().strokeBorder(.white.opacity(0.13), lineWidth: size * 0.15).padding(size * 0.05)
                Circle().strokeBorder(.black.opacity(0.24), lineWidth: size * 0.05)
                Text(letter ?? String(name.prefix(1)).uppercased())
                    .font(.custom(Face.black.rawValue, fixedSize: size * 0.47))
                    .foregroundStyle(plate == "15" ? Theme.onLime : .white)
            }
        }
        .frame(width: size, height: size)
        .clipShape(.circle)
        .accessibilityHidden(true)
    }
}
