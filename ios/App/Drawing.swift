import SwiftUI

extension Path {
    /// Draws an SVG path. It knows the commands the website's drawings use: M, L, H, V, Q, C and Z, all in whole positions.
    init(svg text: String) {
        let letters = Array(text.utf8)
        var at = 0

        func number() -> CGFloat? {
            while at < letters.count, letters[at] == 32 || letters[at] == 44 { at += 1 }
            let from = at
            if at < letters.count, letters[at] == 45 { at += 1 }
            while at < letters.count, (48...57).contains(letters[at]) || letters[at] == 46 { at += 1 }
            guard at > from, let value = Double(String(decoding: letters[from..<at], as: UTF8.self)) else { return nil }
            return CGFloat(value)
        }
        func point() -> CGPoint? {
            guard let x = number(), let y = number() else { return nil }
            return CGPoint(x: x, y: y)
        }

        var path = Path(), here = CGPoint.zero
        while at < letters.count {
            let command = letters[at]
            at += 1
            switch command {
            case UInt8(ascii: "M"):
                if let to = point() { path.move(to: to); here = to }
                while let to = point() { path.addLine(to: to); here = to }
            case UInt8(ascii: "L"):
                while let to = point() { path.addLine(to: to); here = to }
            case UInt8(ascii: "H"):
                while let x = number() { here.x = x; path.addLine(to: here) }
            case UInt8(ascii: "V"):
                while let y = number() { here.y = y; path.addLine(to: here) }
            case UInt8(ascii: "Q"):
                while let bend = point(), let to = point() { path.addQuadCurve(to: to, control: bend); here = to }
            case UInt8(ascii: "C"):
                while let one = point(), let two = point(), let to = point() { path.addCurve(to: to, control1: one, control2: two); here = to }
            case UInt8(ascii: "Z"):
                path.closeSubpath()
            default:
                break
            }
        }
        self = path
    }
}

extension Color {
    /// A colour written the way the website writes them, like 0xC8F53D.
    init(_ hex: UInt32) {
        self.init(red: Double(hex >> 16 & 0xFF) / 255, green: Double(hex >> 8 & 0xFF) / 255, blue: Double(hex & 0xFF) / 255)
    }
}

/// The front and back of the body, from Body.json, which comes from the website's drawing.
struct BodyDrawing {
    struct Side {
        var base: [(path: Path, strength: Double)]
        var areas: [String: Path]
    }

    var box: CGRect
    var front: Side
    var back: Side

    static let shared = BodyDrawing()

    private init() {
        struct File: Decodable {
            var view: [CGFloat]
            var front: [String: String]
            var back: [String: String]
        }
        guard
            let url = Bundle.main.url(forResource: "Body", withExtension: "json"), let data = try? Data(contentsOf: url),
            let file = try? JSONDecoder().decode(File.self, from: data), file.view.count == 4
        else {
            box = CGRect(x: 0, y: 0, width: 1, height: 1)
            front = Side(base: [], areas: [:])
            back = front
            return
        }
        func side(_ paths: [String: String]) -> Side {
            let drawn = paths.mapValues { Path(svg: $0) }
            let plain = ["hair": 0.35, "rest": 0.6]
            return Side(
                base: drawn.map { ($0.value, plain[$0.key] ?? 1) },
                areas: drawn.filter { plain[$0.key] == nil })
        }
        box = CGRect(x: file.view[0], y: file.view[1], width: file.view[2], height: file.view[3])
        front = side(file.front)
        back = side(file.back)
    }

    /// The area under a finger. A near miss counts, because some muscles are small.
    func area(at point: CGPoint, front showsFront: Bool) -> String? {
        let areas = (showsFront ? front : back).areas
        if let hit = areas.first(where: { $0.value.contains(point) }) { return hit.key }
        for reach in [22.0, 44.0] {
            let near = areas.first { $0.value.strokedPath(StrokeStyle(lineWidth: reach)).contains(point) }
            if let near { return near.key }
        }
        return nil
    }
}

/// One side of the body, with some areas lit up from 1 to 4.
struct BodyMap: View {
    static let brightness: [Color] = [.clear, Color(0x59693F), Color(0x7E9B46), Color(0xA3C842), Theme.lime]

    var front: Bool
    var levels: [String: Int]
    var picked: ((String) -> Void)?

    var body: some View {
        let drawing = BodyDrawing.shared, side = front ? drawing.front : drawing.back
        GeometryReader { space in
            let scale = space.size.width / drawing.box.width
            Canvas { context, _ in
                context.scaleBy(x: scale, y: scale)
                context.translateBy(x: -drawing.box.minX, y: -drawing.box.minY)
                for part in side.base { context.fill(part.path, with: .color(Color(0x35414F).opacity(part.strength))) }
                for (area, level) in levels where level > 0 {
                    if let path = side.areas[area] { context.fill(path, with: .color(Self.brightness[min(level, 4)])) }
                }
            }
            .contentShape(.rect)
            .gesture(
                SpatialTapGesture().onEnded { tap in
                    let point = CGPoint(x: tap.location.x / scale + drawing.box.minX, y: tap.location.y / scale + drawing.box.minY)
                    if let area = drawing.area(at: point, front: front) { picked?(area) }
                },
                including: picked == nil ? .none : .all)
        }
        .aspectRatio(drawing.box.width / drawing.box.height, contentMode: .fit)
        .accessibilityHidden(true)
    }
}
