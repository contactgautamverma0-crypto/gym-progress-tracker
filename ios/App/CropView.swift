import ImageIO
import PhotosUI
import SwiftUI

/// Move and pinch a photo until the part you want is inside the frame.
struct CropView: View {
    @Environment(\.dismiss) private var dismiss
    var image: UIImage
    /// Width over height.
    var ratio: CGFloat
    var round: Bool
    var title: String
    var use: (CGRect) async -> Bool

    @State private var zoom: CGFloat = 1
    @State private var moved = CGSize.zero
    @State private var zooming: CGFloat = 1
    @State private var moving = CGSize.zero
    /// The part of the photo inside the frame.
    @State private var chosen: CGRect?
    @State private var saving = false

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                GeometryReader { space in
                    let frame = Self.frame(in: space.size, ratio)
                    let fit = max(frame.width / image.size.width, frame.height / image.size.height)
                    let now = Self.kept(moved, moving, zoom * zooming, fit, image.size, frame)
                    ZStack {
                        Image(uiImage: image).resizable()
                            .frame(width: image.size.width * fit * now.zoom, height: image.size.height * fit * now.zoom)
                            .offset(now.moved)
                        Shade(hole: frame, round: round).fill(Theme.background.opacity(0.72), style: FillStyle(eoFill: true))
                        RoundedRectangle(cornerRadius: round ? frame.width / 2 : 20).strokeBorder(Theme.lime, lineWidth: 2.5).frame(width: frame.width, height: frame.height)
                    }
                    .frame(width: space.size.width, height: space.size.height)
                    .clipped().contentShape(.rect)
                    .gesture(DragGesture().onChanged { moving = $0.translation }.onEnded { _ in
                        moved = now.moved
                        moving = .zero
                    })
                    .simultaneousGesture(MagnifyGesture().onChanged { zooming = $0.magnification }.onEnded { _ in
                        zoom = now.zoom
                        zooming = 1
                    })
                    .onChange(of: now.zoom, initial: true) { chosen = Self.part(now, fit, image.size, frame) }
                    .onChange(of: now.moved) { chosen = Self.part(now, fit, image.size, frame) }
                }
                VStack(spacing: 12) {
                    Text("Drag to move it, pinch to zoom.").font(.spot(15)).foregroundStyle(Theme.quiet)
                    Button(action: save) { if saving { ProgressView().tint(Theme.onLime) } else { Text("Use this photo") } }
                        .buttonStyle(BigButton()).disabled(saving).accessibilityIdentifier("use-photo")
                }
                .padding(16).column()
            }
            .screen()
            .navigationTitle(title).navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
        .presentationBackground(Theme.background)
        .interactiveDismissDisabled()
    }

    static func frame(in space: CGSize, _ ratio: CGFloat) -> CGSize {
        let width = min(space.width - 32, 460, (space.height - 40) * ratio)
        return CGSize(width: width, height: width / ratio)
    }

    /// Never lets the frame see past the photo's edges.
    static func kept(_ moved: CGSize, _ moving: CGSize, _ zoom: CGFloat, _ fit: CGFloat, _ image: CGSize, _ frame: CGSize) -> (zoom: CGFloat, moved: CGSize) {
        let zoom = min(max(zoom, 1), 6)
        let slack = CGSize(width: (image.width * fit * zoom - frame.width) / 2, height: (image.height * fit * zoom - frame.height) / 2)
        func held(_ value: CGFloat, _ most: CGFloat) -> CGFloat { min(max(value, -most), max(0, most)) }
        return (zoom, CGSize(width: held(moved.width + moving.width, slack.width), height: held(moved.height + moving.height, slack.height)))
    }

    /// The part of the photo inside the frame, in the photo's own points.
    static func part(_ now: (zoom: CGFloat, moved: CGSize), _ fit: CGFloat, _ image: CGSize, _ frame: CGSize) -> CGRect {
        let scale = fit * now.zoom, size = CGSize(width: frame.width / scale, height: frame.height / scale)
        return CGRect(
            x: (image.width - size.width) / 2 - now.moved.width / scale, y: (image.height - size.height) / 2 - now.moved.height / scale,
            width: size.width, height: size.height)
    }

    private func save() {
        guard let chosen else { return }
        saving = true
        Task {
            if await use(chosen) { dismiss() }
            saving = false
        }
    }

    /// Everything but the frame.
    private struct Shade: Shape {
        var hole: CGSize
        var round: Bool

        func path(in rect: CGRect) -> Path {
            var path = Path(rect)
            let box = CGRect(x: rect.midX - hole.width / 2, y: rect.midY - hole.height / 2, width: hole.width, height: hole.height)
            path.addPath(round ? Path(ellipseIn: box) : Path(roundedRect: box, cornerRadius: 20))
            return path
        }
    }
}

/// Photos from the phone, made small enough to send.
enum Photos {
    /// The photo you picked, the right way up and no bigger than it needs to be.
    static func open(_ data: Data, most: Int = 2400) async -> UIImage? {
        await Task.detached(priority: .userInitiated) {
            guard let source = CGImageSourceCreateWithData(data as CFData, nil) else { return nil }
            let settings: [CFString: Any] = [
                kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: most,
            ]
            return CGImageSourceCreateThumbnailAtIndex(source, 0, settings as CFDictionary).map { UIImage(cgImage: $0) }
        }.value
    }

    /// Part of a photo as a JPEG, smaller or plainer until it fits. Drawing it again leaves out where it was taken.
    static func jpeg(_ image: UIImage, part: CGRect, width: Int, ratio: CGFloat, most: Int) async -> Data? {
        await Task.detached(priority: .userInitiated) {
            var width = width
            while width >= 160 {
                let size = CGSize(width: CGFloat(width), height: (CGFloat(width) / ratio).rounded())
                let format = UIGraphicsImageRendererFormat()
                format.scale = 1
                format.opaque = true
                format.preferredRange = .standard
                let drawn = UIGraphicsImageRenderer(size: size, format: format).image { _ in
                    let scale = size.width / part.width
                    image.draw(in: CGRect(x: -part.minX * scale, y: -part.minY * scale, width: image.size.width * scale, height: image.size.height * scale))
                }
                for quality in [0.86, 0.76, 0.66, 0.55] {
                    if let data = drawn.jpegData(compressionQuality: quality), data.count <= most { return data }
                }
                width = width * 3 / 8 * 2  // three quarters, and still even
            }
            return nil
        }.value
    }
}

/// The phone's own share sheet.
struct ShareSheet: UIViewControllerRepresentable {
    var items: [Any]

    func makeUIViewController(context: Context) -> UIActivityViewController { UIActivityViewController(activityItems: items, applicationActivities: nil) }
    func updateUIViewController(_ sheet: UIActivityViewController, context: Context) {}
}
