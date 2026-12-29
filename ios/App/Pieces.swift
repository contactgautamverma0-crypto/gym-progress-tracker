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
    @Environment(Gym.self) private var gym
    var path: String?
    var size: CGFloat = 56

    var body: some View {
        AsyncImage(url: gym.api.picture(path)) { image in
            image.resizable().scaledToFill()
        } placeholder: {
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
        ZStack {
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
                // Ten minutes past the end, you're not resting any more.
                if left > -600 { HStack(spacing: 12) {
                    Image(systemName: left > 0 ? "timer" : "figure.strengthtraining.traditional")
                        .font(.system(size: 20, weight: .bold))
                    VStack(alignment: .leading, spacing: 0) {
                        Text(left > 0 ? clock(left) : "Rest's over")
                            .font(.spot(20, .black, relativeTo: .title3)).monospacedDigit()
                        Text("Rested \(clock(time.date.timeIntervalSince(timer.started)))")
                            .font(.spot(13, relativeTo: .caption)).monospacedDigit().opacity(0.75)
                    }
                    Spacer(minLength: 4)
                    Button("+30 s") { rest.add(30) }
                        .font(.spot(15, .bold)).frame(minWidth: 58, minHeight: 44)
                        .accessibilityLabel("Rest 30 seconds longer")
                    Button { rest.stop() } label: { Image(systemName: "xmark").font(.system(size: 15, weight: .bold)).frame(width: 44, height: 44) }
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

func clock(_ seconds: TimeInterval) -> String {
    let whole = Int(max(0, seconds).rounded(.up))
    return String(format: "%d:%02d", whole / 60, whole % 60)
}

extension View {
    func restBar() -> some View {
        safeAreaInset(edge: .bottom, spacing: 0) { RestBar() }
    }

    /// Keeps lines a comfortable length on an iPad.
    func column() -> some View { frame(maxWidth: 700).frame(maxWidth: .infinity) }

    func screen() -> some View {
        frame(maxWidth: .infinity, maxHeight: .infinity).background(Theme.background.ignoresSafeArea())
    }
}
