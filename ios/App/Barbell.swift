import SwiftUI

/// Which plates go on each side of a 20 kg bar. The same sums as gym_tracker/plates.py.
struct Plates: Equatable {
    static let bar = 20.0

    var target: Double
    /// Heaviest first, the order they go on.
    var side: [Double]
    /// What it comes to, or nil when it's lighter than the bar.
    var loaded: Double?

    init?(_ target: Double) {
        guard target.isFinite, (0...10_000).contains(target) else { return nil }
        self.target = target
        side = []
        guard target >= Self.bar else { return }
        // In whole quarter-kilos, so 0.1 + 0.2 never matters.
        var left = (Int((target * 4 + 0.5).rounded(.down)) - 80) / 2
        for size in [100, 80, 60, 40, 20, 10, 5, 2, 1] {
            side += Array(repeating: Double(size) / 4, count: left / size)
            left %= size
        }
        loaded = Self.bar + 2 * side.reduce(0, +)
    }

    var words: String {
        guard let loaded else { return "Lighter than the 20 kg bar." }
        let plates = side.isEmpty ? "Just the 20 kg bar" : "Each side: \(side.map(\.plain).joined(separator: " + ")) kg"
        return plates + (abs(loaded - target) < 1e-9 ? "." : " (nearest load \(loaded.plain) kg).")
    }
}

/// One plate, in the colours used in competition.
enum Plate {
    static func colour(_ name: String) -> Color {
        switch name {
        case "25": Color(0xD93A3F)
        case "20": Color(0x2F6AE0)
        case "15": Color(0xEEBC2F)
        case "10": Color(0x25A35C)
        case "5", "0.5": Color(0xE7E7E1)
        case "2.5": Color(0xB8323A)
        case "1.25": Color(0xC4C9CF)
        default: Color(0x8D949C)
        }
    }

    static func size(_ weight: Double) -> CGSize {
        switch weight {
        case 25: CGSize(width: 30, height: 200)
        case 20: CGSize(width: 26, height: 200)
        case 15: CGSize(width: 22, height: 200)
        case 10: CGSize(width: 18, height: 200)
        case 5: CGSize(width: 15, height: 136)
        case 2.5: CGSize(width: 12, height: 104)
        case 1.25: CGSize(width: 10, height: 84)
        case 0.5: CGSize(width: 7, height: 68)
        default: CGSize(width: 6, height: 58)
        }
    }
}

/// The bar from the side with its plates on, drawn on a 1000 by 240 grid like the website's.
struct Barbell: View {
    var plates: Plates

    private static let steel = Gradient(stops: [
        .init(color: Color(0xF1F3F5), location: 0), .init(color: Color(0xA7AEB6), location: 0.45), .init(color: Color(0x565D65), location: 1),
    ])
    private static let shade = Gradient(stops: [
        .init(color: .white.opacity(0.3), location: 0), .init(color: .white.opacity(0.05), location: 0.3),
        .init(color: .black.opacity(0.08), location: 0.75), .init(color: .black.opacity(0.32), location: 1),
    ])

    var body: some View {
        Canvas { context, size in
            context.scaleBy(x: size.width / 1000, y: size.width / 1000)
            func metal(_ x: CGFloat, _ y: CGFloat, _ width: CGFloat, _ height: CGFloat, _ corner: CGFloat) {
                let shape = Path(roundedRect: CGRect(x: x, y: y, width: width, height: height), cornerRadius: corner)
                context.fill(shape, with: .linearGradient(Self.steel, startPoint: CGPoint(x: x, y: y), endPoint: CGPoint(x: x, y: y + height)))
            }
            metal(16, 107, 290, 26, 5)
            metal(694, 107, 290, 26, 5)
            metal(300, 112, 400, 16, 3)
            metal(292, 94, 16, 52, 4)
            metal(692, 94, 16, 52, 4)

            // They squeeze up when there are more than fit.
            let sizes = plates.side.map { (weight: $0, size: Plate.size($0)) }
            let all = sizes.reduce(10) { $0 + $1.size.width + 3 }, squeeze = min(1, 262 / all)
            var out: CGFloat = 0
            for (weight, size) in sizes {
                let width = size.width * squeeze
                for x in [292 - out - width, 708 + out] {
                    let shape = Path(roundedRect: CGRect(x: x, y: 120 - size.height / 2, width: width, height: size.height), cornerRadius: 3)
                    context.fill(shape, with: .color(Plate.colour(weight.plain)))
                    context.fill(shape, with: .linearGradient(Self.shade, startPoint: CGPoint(x: x, y: 0), endPoint: CGPoint(x: x + width, y: 0)))
                    context.stroke(shape, with: .color(.black.opacity(0.35)), lineWidth: 1.5)
                }
                out += width + 3 * squeeze
            }
            metal(292 - out - 10, 100, 10, 40, 3)
            metal(708 + out, 100, 10, 40, 3)
        }
        .aspectRatio(1000 / 240, contentMode: .fit)
        .accessibilityHidden(true)
    }
}
