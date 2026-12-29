import SwiftUI

/// What the app does, in five cards. It shows once, the first time you sign in, and You has a button to see it again.
struct TourView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var at: Int? = 0

    private struct Slide {
        var picture: String
        var title: String
        var words: String
    }

    private static let slides = [
        Slide(picture: "TourLog", title: "Log your lifts", words: "Tap Log, or an exercise in today's plan. Next time, the app tells you what to lift."),
        Slide(picture: "TourFinder", title: "Find any exercise", words: "More than 250, with pictures and steps. Tap a muscle, pick your equipment and go."),
        Slide(picture: "TourFood", title: "Scan your food", words: "Take a photo to get its calories and macros, or tap a meal idea to log it."),
        Slide(picture: "TourPhoto", title: "Show it off", words: "Swipe right on Today, or tap the plus at the top left, to put your workout or meal on a photo."),
        Slide(picture: "TourFriends", title: "Beat your friends", words: "Share your progress with someone and go head to head on every lift you both do."),
    ]

    var body: some View {
        let last = Self.slides.count - 1
        VStack(spacing: 0) {
            Button("Skip") { dismiss() }.font(.spot(17, .bold)).foregroundStyle(Theme.quiet).frame(minWidth: 60, minHeight: 44).contentShape(.rect).buttonStyle(.plain)
                .frame(maxWidth: .infinity, alignment: .trailing).padding(.horizontal, 14).accessibilityIdentifier("skip-tour")
            ScrollView(.horizontal) {
                LazyHStack(spacing: 0) {
                    ForEach(Self.slides.indices, id: \.self) { card(Self.slides[$0]).containerRelativeFrame(.horizontal) }
                }
                .scrollTargetLayout()
            }
            .scrollIndicators(.hidden).scrollTargetBehavior(.paging).scrollPosition(id: $at)
            HStack(spacing: 8) {
                ForEach(Self.slides.indices, id: \.self) { n in Capsule().fill(n == at ? Theme.lime : Theme.line).frame(width: n == at ? 22 : 8, height: 8) }
            }
            .animation(.snappy, value: at).padding(.vertical, 18).accessibilityHidden(true)
            Button(at == last ? "Start" : "Next") { if let at, at < last { withAnimation(.snappy) { self.at = at + 1 } } else { dismiss() } }
                .buttonStyle(BigButton()).padding(.horizontal, 22).padding(.bottom, 12).frame(maxWidth: 520).accessibilityIdentifier("next-slide")
        }
        .screen()
        .presentationBackground(Theme.background)
    }

    private func card(_ slide: Slide) -> some View {
        VStack(spacing: 12) {
            Image(slide.picture).resizable().scaledToFit().clipShape(.rect(cornerRadius: 30)).accessibilityHidden(true).padding(.bottom, 10)
            Text(slide.title).font(.spot(32, .black, relativeTo: .largeTitle)).tracking(-0.9).foregroundStyle(Theme.text).accessibilityAddTraits(.isHeader)
            Text(slide.words).font(.spot(18)).foregroundStyle(Theme.quiet).fixedSize(horizontal: false, vertical: true)
        }
        .multilineTextAlignment(.center).padding(.horizontal, 26).frame(maxWidth: 560)
    }
}

/// Bits in the colours of the plates, falling for a new record.
struct Confetti: View {
    @Environment(\.accessibilityReduceMotion) private var calm
    @State private var started = Date.now
    @State private var bits = (0..<90).map { _ in Bit() }

    private struct Bit {
        var across = Double.random(in: -0.05...1.05)
        var sway = Double.random(in: 0...6)
        var spin = Double.random(in: -9...9)
        var speed = Double.random(in: 90...330)
        var delay = Double.random(in: 0...0.45)
        var size = Double.random(in: 8...15)
        var colour = Plate.colour(["25", "20", "15", "10", "5"].randomElement()!)
    }

    static let lasts = 2.8  // seconds

    var body: some View {
        if !calm {
            TimelineView(.animation) { time in
                Canvas { context, size in
                    let now = time.date.timeIntervalSince(started)
                    guard now < Self.lasts else { return }
                    for bit in bits where now > bit.delay {
                        let age = now - bit.delay, turn = age * bit.spin
                        var piece = context
                        piece.translateBy(x: CGFloat(Double(size.width) * bit.across + sin(age * 3 + bit.sway) * 24), y: CGFloat(-20 + bit.speed * age + 170 * age * age))
                        piece.rotate(by: .radians(turn))
                        piece.opacity = min(1, (Self.lasts - now) / 0.6)
                        let tall = bit.size * (0.25 + 0.4 * abs(cos(turn)))
                        piece.fill(Path(CGRect(x: -bit.size / 2, y: -tall / 2, width: bit.size, height: tall)), with: .color(bit.colour))
                    }
                }
            }
            .ignoresSafeArea().allowsHitTesting(false).accessibilityHidden(true)
        }
    }
}
