import ActivityKit
import SwiftUI
import WidgetKit

@main
struct SpotMeBroApp: App {
    @State private var gym: Gym
    @State private var rest: Rest
    @Environment(\.scenePhase) private var phase

    init() {
        let gym = Gym(), rest = Rest()
        _gym = State(initialValue: gym)
        _rest = State(initialValue: rest)
        let wrist = WatchLink.shared
        gym.changed = { [weak gym] in
            WidgetCenter.shared.reloadAllTimelines()
            wrist.share(key: gym?.key, server: gym?.server)
        }
        rest.changed = { RestAlerts.follow($0) }
        RestControl.add = { rest.add($0) }
        RestControl.stop = { rest.stop() }
        wrist.start()
        wrist.share(key: gym.key, server: gym.server)
        Look.apply()
    }

    var body: some Scene {
        WindowGroup {
            Group {
                if gym.signedIn { MainView() } else { SignInView() }
            }
            .environment(gym)
            .environment(rest)
            .tint(Theme.lime)
            .preferredColorScheme(.dark)
        }
        .onChange(of: phase) { _, now in
            guard now == .active else { return }
            rest.reload()
            Task { await gym.refresh() }
        }
    }
}

struct MainView: View {
    enum Tab: Hashable { case today, log, progress, you }

    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
    @State private var tab = Tab.today
    @State private var logging: Exercise?

    var body: some View {
        TabView(selection: $tab) {
            TodayView(log: { logging = $0 })
                .restBar()
                .tabItem { Label("Today", systemImage: "calendar") }
                .tag(Tab.today)
            ExercisesView(log: { logging = $0 })
                .restBar()
                .tabItem { Label("Log", systemImage: "plus.circle.fill") }
                .tag(Tab.log)
            LiftsView()
                .restBar()
                .tabItem { Label("Progress", systemImage: "chart.line.uptrend.xyaxis") }
                .tag(Tab.progress)
            YouView()
                .restBar()
                .tabItem { Label("You", systemImage: "person.crop.circle") }
                .tag(Tab.you)
        }
        .sheet(item: $logging) { LogView(exercise: $0) }
        .overlay(alignment: .top) { if logging == nil { BannerView() } }
        .task {
            await gym.refresh()
            await gym.loadExercises()  // so the list is there straight away, and with no signal
        }
        .onOpenURL { url in
            switch url.host() {
            case "log": tab = .log
            case "progress": tab = .progress
            default: tab = .today
            }
        }
    }
}

/// Navigation and tab bars in the app's own font and colours.
enum Look {
    static func apply() {
        _ = Face.ready
        func font(_ size: CGFloat) -> UIFont {
            UIFont(name: Face.black.rawValue, size: size) ?? .systemFont(ofSize: size, weight: .heavy)
        }
        let bar = UINavigationBarAppearance()
        bar.configureWithTransparentBackground()
        bar.largeTitleTextAttributes = [.font: font(34), .foregroundColor: UIColor(Theme.text), .kern: -0.8]
        bar.titleTextAttributes = [.font: font(17), .foregroundColor: UIColor(Theme.text)]
        UINavigationBar.appearance().scrollEdgeAppearance = bar
        let scrolled = UINavigationBarAppearance()
        scrolled.configureWithDefaultBackground()
        scrolled.titleTextAttributes = bar.titleTextAttributes
        scrolled.largeTitleTextAttributes = bar.largeTitleTextAttributes
        UINavigationBar.appearance().standardAppearance = scrolled
    }
}
