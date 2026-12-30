import SwiftUI

struct Card<Content: View>: View {
    var padding: CGFloat = 16
    @ViewBuilder var content: Content

    var body: some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.card, in: .rect(cornerRadius: 22))
    }
}

struct BigButton: ButtonStyle {
    var quiet = false
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.spot(17, .bold))
            .frame(maxWidth: .infinity, minHeight: 54)
            .foregroundStyle(quiet ? Theme.text : Theme.onLime)
            .background(quiet ? Theme.raised : Theme.lime, in: .rect(cornerRadius: 17))
            .opacity(enabled ? (configuration.isPressed ? 0.8 : 1) : 0.45)
            .scaleEffect(configuration.isPressed ? 0.985 : 1)
    }
}

/// A round button for picking one of a few things. All of it can be tapped, not just the words.
struct ChipStyle: ButtonStyle {
    var on = false
    var resting = Theme.card

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.spot(15, .bold, relativeTo: .subheadline))
            .foregroundStyle(on ? Theme.onLime : Theme.text)
            .padding(.horizontal, 15).frame(minHeight: 44)
            .background(on ? Theme.lime : resting, in: .capsule)
            .opacity(configuration.isPressed ? 0.7 : 1)
            .contentShape(.capsule)
    }
}

struct Chip: View {
    var name: String
    var on: Bool
    var tap: () -> Void

    var body: some View {
        Button(name, action: tap).buttonStyle(ChipStyle(on: on)).accessibilityAddTraits(on ? .isSelected : [])
    }
}

/// A small picture button, with room around it for a thumb.
struct IconLabel: View {
    var icon: String
    var size: CGFloat = 17

    var body: some View {
        Image(systemName: icon).font(.system(size: size, weight: .semibold)).frame(width: 44, height: 44).contentShape(.rect)
    }
}

/// How far along something is, from 0 to 1.
struct Meter: View {
    var share: Double
    var colour = Theme.lime
    var track = Theme.raised
    var height: CGFloat = 6

    var body: some View {
        GeometryReader { space in
            ZStack(alignment: .leading) {
                Capsule().fill(track)
                if share > 0 { Capsule().fill(colour).frame(width: max(height, space.size.width * CGFloat(min(share, 1)))) }
            }
        }
        .frame(height: height)
        .accessibilityHidden(true)
    }
}

/// While a screen loads, or why it couldn't.
struct Waiting: View {
    var problem: String?
    var again: () async -> Void

    var body: some View {
        if let problem {
            VStack(spacing: 14) {
                Text(problem).font(.spot(17)).foregroundStyle(Theme.quiet).multilineTextAlignment(.center)
                Button("Try again") { Task { await again() } }.buttonStyle(ChipStyle())
            }
            .frame(maxWidth: .infinity).padding(.top, 60)
        } else {
            ProgressView().frame(maxWidth: .infinity).padding(.top, 90)
        }
    }
}

/// A row that opens something, inside a card with others.
struct RowLabel: View {
    var name: String
    var icon: String
    var detail = ""
    var opens = "chevron.right"

    var body: some View {
        HStack(spacing: 13) {
            Image(systemName: icon).font(.system(size: 18, weight: .semibold)).foregroundStyle(Theme.lime).frame(width: 26)
            Text(name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
            Spacer(minLength: 6)
            if !detail.isEmpty { Text(detail).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).lineLimit(1) }
            if !opens.isEmpty { Image(systemName: opens).font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet) }
        }
        .padding(.horizontal, 16).frame(minHeight: 54).contentShape(.rect)
    }
}

struct SectionTitle: View {
    var words: String
    var body: some View {
        Text(words)
            .font(.spot(21, .black, relativeTo: .title3))
            .foregroundStyle(Theme.text)
            .accessibilityAddTraits(.isHeader)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// An exercise's picture, or a dumbbell when there isn't one.
struct LiftPicture: View {
    var path: String?
    var size: CGFloat = 56

    var body: some View {
        Picture(path: path, size: size) {
            Image(systemName: "dumbbell.fill")
                .font(.system(size: size * 0.34))
                .foregroundStyle(Theme.quiet)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(Theme.raised)
        }
        .frame(width: size, height: size)
        .clipShape(.rect(cornerRadius: size * 0.24))
        .accessibilityHidden(true)
    }
}

struct Stat: View {
    var value: String
    var label: String
    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(value).font(.spot(24, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
                .minimumScaleFactor(0.6).lineLimit(1)
            Text(label).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

/// Good news and problems, at the top for a few seconds.
struct BannerView: View {
    @Environment(Gym.self) private var gym

    var body: some View {
        ZStack(alignment: .top) {
            if let banner = gym.banner, banner.kind == .record { Confetti().id(banner.words) }
            if let banner = gym.banner {
                HStack(spacing: 11) {
                    Image(systemName: icon(banner.kind)).foregroundStyle(banner.kind == .problem ? Theme.flame : Theme.lime)
                    Text(banner.words).font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                }
                .padding(.horizontal, 16).padding(.vertical, 13)
                .background(Theme.raised, in: .rect(cornerRadius: 18))
                .shadow(color: .black.opacity(0.5), radius: 18, y: 8)
                .padding(.horizontal, 16).padding(.top, 6)
                .transition(.move(edge: .top).combined(with: .opacity))
                .onTapGesture { gym.banner = nil }
                .accessibilityIdentifier("banner")
                .task(id: banner) {
                    AccessibilityNotification.Announcement(banner.words).post()
                    try? await Task.sleep(for: .seconds(4))
                    if !Task.isCancelled { gym.banner = nil }
                }
            }
        }
        .animation(.snappy, value: gym.banner)
        .sensoryFeedback(trigger: gym.banner) { _, now in
            switch now?.kind {
            case .record: .success
            case .problem: .error
            default: nil
            }
        }
    }

    private func icon(_ kind: Gym.Banner.Kind) -> String {
        switch kind {
        case .good: "checkmark.circle.fill"
        case .record: "trophy.fill"
        case .problem: "exclamationmark.triangle.fill"
        }
    }
}

/// The rest timer, above the tab bar while it's going.
struct RestBar: View {
    @Environment(Rest.self) private var rest

    var body: some View {
        if let timer = rest.running {
            TimelineView(.periodic(from: .now, by: 1)) { time in
                let left = timer.ends.timeIntervalSince(time.date)
                if !rest.idle(now: time.date) { HStack(spacing: 12) {
                    Image(systemName: left > 0 ? "timer" : "figure.strengthtraining.traditional")
                        .font(.system(size: 20, weight: .bold))
                    VStack(alignment: .leading, spacing: 0) {
                        Text(left > 0 ? clock(left) : "Rest's over")
                            .font(.spot(20, .black, relativeTo: .title3)).monospacedDigit()
                        Text("Rested \(clock(time.date.timeIntervalSince(timer.started)))")
                            .font(.spot(13, relativeTo: .caption)).monospacedDigit().opacity(0.75)
                    }
                    Spacer(minLength: 4)
                    Button { rest.add(30) } label: { Text("+30 s").font(.spot(15, .bold)).frame(minWidth: 58, minHeight: 44).contentShape(.rect) }
                        .accessibilityLabel("Rest 30 seconds longer")
                    Button { rest.stop() } label: { IconLabel(icon: "xmark", size: 15) }
                        .accessibilityLabel("Stop the rest timer")
                }
                .foregroundStyle(Theme.onLime)
                .buttonStyle(.plain)
                .padding(.leading, 16).padding(.trailing, 6).padding(.vertical, 6)
                .background(Theme.lime, in: .rect(cornerRadius: 20))
                .padding(.horizontal, 12).padding(.bottom, 8) }
            }
            .transition(.move(edge: .bottom).combined(with: .opacity))
            .accessibilityElement(children: .contain)
            .accessibilityIdentifier("rest-bar")
        }
    }
}

/// Puts the number pad away. It has no return key of its own.
struct KeyboardDone: ToolbarContent {
    var focused: Bool
    var done: () -> Void

    var body: some ToolbarContent {
        ToolbarItemGroup(placement: .keyboard) {
            if focused {
                Spacer()
                Button(action: done) { Text("Done").font(.spot(17, .bold)).fixedSize() }
            }
        }
    }
}

@MainActor func hideKeyboard() { UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil) }

func clock(_ seconds: TimeInterval) -> String {
    let whole = Int(max(0, seconds).rounded(.up))
    return String(format: "%d:%02d", whole / 60, whole % 60)
}

extension View {
    @ViewBuilder func restBar() -> some View {
        // TEMPORARY
        if ProcessInfo.processInfo.environment["SPOT_ROOM"] == "old" { safeAreaInset(edge: .bottom, spacing: 0) { RestBar() } } else { modifier(RestOver()) }
    }

    /// Leaves room at the bottom for the rest timer. For the page and whatever is fixed to the bottom of it.
    func restRoom() -> some View { modifier(RestRoom()) }

    /// How every sheet starts: our background, and no rest timer over it.
    func sheetPage() -> some View { presentationBackground(Theme.background).environment(\.restHeight, 0) }

    /// A button that stays at the bottom, with the page fading out behind it.
    func footer(@ViewBuilder _ content: () -> some View) -> some View {
        safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 10, content: content)
                .padding(.horizontal, 16).padding(.top, 24).padding(.bottom, 10).column()
                .background {
                    LinearGradient(
                        stops: [.init(color: Theme.background.opacity(0), location: 0), .init(color: Theme.background.opacity(0.95), location: 0.35), .init(color: Theme.background, location: 1)],
                        startPoint: .top, endPoint: .bottom
                    )
                    .ignoresSafeArea(edges: .bottom)
                }
        }
        .restRoom()
    }

    /// Keeps lines a comfortable length on an iPad.
    func column() -> some View { modifier(Column()) }

    func screen() -> some View {
        frame(maxWidth: .infinity, maxHeight: .infinity).background(Theme.background.ignoresSafeArea()).restRoom()
    }
}

private struct RestHeightKey: EnvironmentKey { static let defaultValue: CGFloat = 0 }

extension EnvironmentValues {
    /// How much of the bottom of the page the rest timer covers.
    var restHeight: CGFloat {
        get { self[RestHeightKey.self] }
        set { self[RestHeightKey.self] = newValue }
    }
}

/// Keeps the rest timer over the bottom of a whole tab. A navigation stack doesn't pass its safe area on to its pages,
/// so they're told how much it covers and leave the room themselves. It hides while you type.
private struct RestOver: ViewModifier {
    @State private var height: CGFloat = 0
    @State private var typing = false

    func body(content: Content) -> some View {
        content
            .environment(\.restHeight, height)
            .overlay(alignment: .bottom) {
                VStack(spacing: 0) { if !typing { RestBar() } }.onGeometryChange(for: CGFloat.self) { $0.size.height } action: { height = $0 }
            }
            .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillShowNotification)) { _ in typing = true }
            .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification)) { _ in typing = false }
    }
}

/// Everything on a page, and whatever is fixed to the bottom of it, stops above the rest timer.
private struct Column: ViewModifier {
    @Environment(\.restHeight) private var height

    func body(content: Content) -> some View {
        content.padding(.bottom, ["inset", "padding", "none", "old"].contains(ProcessInfo.processInfo.environment["SPOT_ROOM"] ?? "") ? 0 : height).frame(maxWidth: 700).frame(maxWidth: .infinity)
    }
}

/// The outermost one on a page leaves the room, and tells the rest there's none to leave.
private struct RestRoom: ViewModifier {
    @Environment(\.restHeight) private var height

    func body(content: Content) -> some View {
        switch ProcessInfo.processInfo.environment["SPOT_ROOM"] ?? "" {  // TEMPORARY
        case "inset": content.environment(\.restHeight, 0).safeAreaInset(edge: .bottom, spacing: 0) { Color.clear.frame(height: height) }
        case "padding": content.environment(\.restHeight, 0).safeAreaPadding(.bottom, height)
        default: content
        }
    }
}
