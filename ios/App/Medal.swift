import SwiftUI

/// A badge drawn as a medal, the same way as on the website: the rim's metal says how hard it is, the face its
/// group, and the shape and emblem its kind. A locked one is dark steel, and fills up as you get closer.
struct Medal: View {
    var badge: Badge
    var size: CGFloat = 74

    /// The metals, easiest first, for the count of each.
    static let tiers: [(tier: Int, name: String, colour: Color)] = [
        (1, "Bronze", Color(0xC27A3E)), (2, "Silver", Color(0xCFD6DE)), (3, "Gold", Color(0xF5C451)), (4, "Elite", Theme.lime),
    ]

    private var earned: Bool { badge.earned != nil }
    private var small: Bool { size < 60 }

    var body: some View {
        Canvas { context, _ in
            context.scaleBy(x: size / 100, y: size / 100)
            let shape = Self.shapes[badge.shape] ?? Self.shapes["coin"]!
            let rim = Self.metals[earned ? badge.tier : 0] ?? Self.metals[1]!
            let metal = GraphicsContext.Shading.linearGradient(rim, startPoint: CGPoint(x: 4, y: 4), endPoint: CGPoint(x: 96, y: 96))
            let enamel = GraphicsContext.Shading.linearGradient(face, startPoint: CGPoint(x: 50, y: 12), endPoint: CGPoint(x: 50, y: 88))
            context.fill(shape.rim, with: metal)
            context.stroke(shape.rim, with: metal, style: StrokeStyle(lineWidth: 4, lineJoin: .round))
            if earned {
                if badge.shape == "coin" {
                    context.stroke(Self.circle(42), with: .color(.black.opacity(0.22)), style: StrokeStyle(lineWidth: 5, dash: [1.6, 1.8]))
                }
                context.fill(shape.face, with: enamel)
                context.fill(shape.face, with: .linearGradient(Self.gloss, startPoint: CGPoint(x: 50, y: 12), endPoint: CGPoint(x: 50, y: 88)))
            } else {
                context.fill(shape.face, with: .color(Color(0x161D26)))
                if badge.percent > 0 {
                    context.drawLayer { layer in
                        layer.clip(to: shape.face)
                        layer.opacity = 0.5
                        layer.fill(Path(CGRect(x: 0, y: 100 - badge.percent, width: 100, height: badge.percent)), with: enamel)
                    }
                }
            }
            if badge.shape == "plate" { context.stroke(Self.circle(30), with: .color(.black.opacity(0.2)), lineWidth: 2) }
            marks(context)
            if !earned, !small {
                context.fill(Self.circle(13, at: CGPoint(x: 81, y: 81)), with: .color(Theme.raised))
                context.draw(Text(Image(systemName: "lock.fill")).font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.quiet), at: CGPoint(x: 81, y: 81))
            }
        }
        .frame(width: size, height: size)
        .shadow(color: earned ? Self.glow[badge.tier] ?? .clear : .clear, radius: size * 0.13)
        .accessibilityHidden(true)
    }

    private var face: Gradient { Self.enamels[badge.group == "plates" ? "plates-\(badge.tier)" : badge.group] ?? Self.enamels["showing-up"]! }

    private func marks(_ context: GraphicsContext) {
        var context = context
        if badge.shape == "shield" { context.translateBy(x: 0, y: -3) }
        let ink = earned ? Color.white : Color(0x9AA5B4)
        if earned { context.addFilter(.shadow(color: .black.opacity(0.4), radius: 1.4)) }
        let symbol = Self.emblems[badge.emblem], label = badge.label
        let showsSymbol = symbol != nil && !(small && !label.isEmpty), showsUnit = !badge.unit.isEmpty && !small
        if let symbol, showsSymbol {
            let big = label.isEmpty
            let place = big ? CGPoint(x: 50, y: 50) : CGPoint(x: 50, y: showsUnit ? 27 : 31)
            context.draw(Text(Image(systemName: symbol)).font(.system(size: big ? 34 : 17, weight: .bold)).foregroundStyle(ink), at: place)
        }
        if !label.isEmpty {
            let long = label.count >= 4, solo = !showsSymbol
            let points: CGFloat = small ? (long ? 29 : 36) : solo ? (long ? 28 : 34) : (long ? 24 : 29)
            let line: CGFloat = solo ? (showsUnit ? 57 : 61) : (showsUnit ? 63 : 68)
            write(label, points, ink, line: line, context)
            if showsUnit { write(badge.unit.uppercased(), 11, ink.opacity(0.9), line: solo ? 73 : 76, context, spread: true) }
        }
    }

    /// Text sitting on a line, in the middle.
    private func write(_ words: String, _ points: CGFloat, _ ink: Color, line: CGFloat, _ context: GraphicsContext, spread: Bool = false) {
        let font = Font.custom((spread ? Face.black : .narrow).rawValue, fixedSize: points)
        let text = context.resolve(Text(words).font(font).kerning(spread ? 0.8 : -0.4).foregroundStyle(ink))
        let size = text.measure(in: CGSize(width: 200, height: 100))
        context.draw(text, at: CGPoint(x: 50 - size.width / 2, y: line - text.firstBaseline(in: size)), anchor: .topLeading)
    }

    // MARK: Paint and shapes, from templates/_medal_defs.html

    nonisolated static let emblems = [
        "dumbbell": "dumbbell.fill", "calendar": "calendar", "flame": "flame.fill", "trophy": "trophy.fill", "user": "figure.stand", "trending-up": "chart.line.uptrend.xyaxis",
    ]

    private static func metal(_ colours: [UInt32]) -> Gradient {
        Gradient(stops: zip(colours, [0, 0.35, 0.6, 0.85, 1]).map { .init(color: Color($0), location: $1) })
    }

    private static let metals: [Int: Gradient] = [
        0: metal([0x4A5566, 0x323C4B, 0x1C232D, 0x3A4452, 0x252D38]),
        1: metal([0xF6C79A, 0xC27A3E, 0x7A4219, 0xE8A86E, 0x9C5A28]),
        2: metal([0xFFFFFF, 0xCFD6DE, 0x7E8894, 0xEEF2F6, 0x9AA4AF]),
        3: metal([0xFFF4BF, 0xF5C451, 0xA8740F, 0xFFE28A, 0xC08A1E]),
        4: metal([0xF6FFD9, 0xC8F53D, 0x5E7A0E, 0xE6FF9E, 0x8DB51C]),
    ]

    private static let glow: [Int: Color] = [
        1: Color(0xC27A3E).opacity(0.3), 2: Color(0xCFD6DE).opacity(0.25), 3: Color(0xF5C451).opacity(0.35), 4: Theme.lime.opacity(0.4),
    ]

    private static func enamel(_ top: UInt32, _ bottom: UInt32) -> Gradient { Gradient(colors: [Color(top), Color(bottom)]) }

    private static let enamels: [String: Gradient] = [
        "showing-up": enamel(0x5B95FF, 0x1D3D99), "records": enamel(0xFF6066, 0x8E1A22),
        "plates-1": enamel(0x33C271, 0x126336), "plates-2": enamel(0xF2B632, 0x8F5F00),
        "plates-3": enamel(0x4683FB, 0x173E9C), "plates-4": enamel(0xF2545A, 0x861A20),
        "bodyweight": enamel(0xA185FF, 0x46268F), "work": enamel(0xFFA24D, 0x9C400A),
    ]

    private static let gloss = Gradient(stops: [
        .init(color: .white.opacity(0.38), location: 0), .init(color: .white.opacity(0.06), location: 0.48), .init(color: .white.opacity(0), location: 0.5),
    ])

    private static func circle(_ radius: CGFloat, at centre: CGPoint = CGPoint(x: 50, y: 50)) -> Path {
        Path(ellipseIn: CGRect(x: centre.x - radius, y: centre.y - radius, width: radius * 2, height: radius * 2))
    }

    private static func corners(_ points: String) -> Path { Path(svg: "M" + points.replacingOccurrences(of: ",", with: " ") + "Z") }

    private static let shapes: [String: (rim: Path, face: Path)] = [
        "coin": (circle(46), circle(38)),
        "plate": (circle(46), circle(39)),
        "octagon": (
            corners("31,4 69,4 96,31 96,69 69,96 31,96 4,69 4,31"), corners("34.4,13 65.6,13 87,34.4 87,65.6 65.6,87 34.4,87 13,65.6 13,34.4")
        ),
        "hexagon": (corners("50,3 91,26.5 91,73.5 50,97 9,73.5 9,26.5"), corners("50,12.5 83.3,31.6 83.3,68.4 50,87.5 16.7,68.4 16.7,31.6")),
        "burst": (
            corners(
                "50,3 60.2,11.8 73.5,9.3 77.9,22.1 90.7,26.5 88.2,39.8 97,50 88.2,60.2 90.7,73.5 77.9,77.9 73.5,90.7 60.2,88.2 "
                    + "50,97 39.8,88.2 26.5,90.7 22.1,77.9 9.3,73.5 11.8,60.2 3,50 11.8,39.8 9.3,26.5 22.1,22.1 26.5,9.3 39.8,11.8"),
            circle(33)
        ),
        "shield": (
            Path(svg: "M50 3L91 14.5V47C91 71 74 87.5 50 97C26 87.5 9 71 9 47V14.5Z"),
            Path(svg: "M50 12.5L83 21.8V47.6C83 66.8 69.2 80 50 87.6C30.8 80 17 66.8 17 47.6V21.8Z")
        ),
        "tile": (
            Path(roundedRect: CGRect(x: 5, y: 5, width: 90, height: 90), cornerRadius: 25),
            Path(roundedRect: CGRect(x: 13, y: 13, width: 74, height: 74), cornerRadius: 19)
        ),
    ]
}
