import ActivityKit
import SwiftUI
import WidgetKit

@main
struct SpotMeBroApp: App {
    @State private var gym: Gym
    @State private var rest: Rest
    @State private var social: Social
    @Environment(\.scenePhase) private var phase

    init() {
        let gym = Gym(), rest = Rest(), social = Social(gym: gym)
        _gym = State(initialValue: gym)
        _social = State(initialValue: social)
        gym.gotRecord = { [weak social] in social?.got($0, $1) }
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
            .environment(social)
            .tint(Theme.lime)
            .preferredColorScheme(.dark)
        }
        .onChange(of: gym.key) {
            Pictures.shared.forget()  // someone else's pictures don't stay on the phone
            social.forget()
        }
        .onChange(of: phase) { _, now in
            guard now == .active else { return }
            rest.reload()
            Task {
                await gym.refresh()
                await social.refresh()  // after the rest, because it takes the website longer
            }
        }
    }
}

/// Where you are in the app, so one screen can send you to another.
@MainActor @Observable
final class Route {
    enum Tab: Hashable { case today, food, log, progress, you }

    var tab = Tab.today
    /// What the exercise list is narrowed down to.
    var filter = ExercisesView.Filter()
    /// The first-time tour is showing.
    var touring = false
    /// The photo studio, while it's over everything.
    private(set) var photo: PhotoStart?
    /// Where dragging sideways scrolls something, so it doesn't open the photo studio as well.
    @ObservationIgnored var sideways: [UUID: CGRect] = [:]

    /// It slides in from the left, like a camera kept beside Today.
    func open(_ photo: PhotoStart) { withAnimation(.snappy(duration: 0.32)) { self.photo = photo } }
    func closePhoto() { withAnimation(.snappy(duration: 0.32)) { photo = nil } }
}

/// Swiping right on Today opens the photo studio.
struct SwipeToPhoto: ViewModifier {
    @Environment(Route.self) private var route

    func body(content: Content) -> some View {
        content.simultaneousGesture(DragGesture(minimumDistance: 24, coordinateSpace: .global).onEnded { drag in
            guard drag.translation.width > 90, abs(drag.translation.height) < 60, !route.sideways.values.contains(where: { $0.contains(drag.startLocation) }) else { return }
            route.open(PhotoStart())
        })
    }
}

/// Something you drag sideways to scroll.
struct Sideways: ViewModifier {
    @Environment(Route.self) private var route
    @State private var id = UUID()

    func body(content: Content) -> some View {
        content.onGeometryChange(for: CGRect.self) { $0.frame(in: .global) } action: { route.sideways[id] = $0 }.onDisappear { route.sideways[id] = nil }
    }
}

struct MainView: View {
    @Environment(Gym.self) private var gym
    @Environment(Social.self) private var social
    @State private var route = Route()
    @State private var logging: Exercise?
    @AppStorage("toured") private var toured = false

    var body: some View {
        TabView(selection: $route.tab) {
            TodayView()
                .restBar()
                .tabItem { Label("Today", systemImage: "calendar") }
                .tag(Route.Tab.today)
            FoodView()
                .restBar()
                .tabItem { Label("Food", systemImage: "fork.knife") }
                .tag(Route.Tab.food)
            ExercisesView()
                .restBar()
                .tabItem { Label("Log", systemImage: "plus.circle.fill") }
                .tag(Route.Tab.log)
            LiftsView()
                .restBar()
                .tabItem { Label("Progress", systemImage: "chart.line.uptrend.xyaxis") }
                .tag(Route.Tab.progress)
            YouView()
                .restBar()
                .tabItem { Label("You", systemImage: "person.crop.circle") }
                .tag(Route.Tab.you)
        }
        .accessibilityHidden(route.photo != nil)
        .overlay {
            if let start = route.photo { PhotoView(start: start) { route.closePhoto() }.id(start.id).transition(.move(edge: .leading)) }
        }
        .environment(route)
        .environment(\.log, { logging = $0 })
        .sheet(item: $logging) { LogView(exercise: $0) }
        .fullScreenCover(isPresented: $route.touring) { TourView().onDisappear { toured = true } }
        .overlay(alignment: .top) { if logging == nil { BannerView() } }
        .task {
            if !toured, !Gym.testing { route.touring = true }
            await gym.refresh()
            await social.refresh()
            await gym.loadExercises()  // so the list is there straight away, and with no signal
        }
        .onOpenURL { url in
            switch url.host() {
            case "log": route.tab = .log
            case "food": route.tab = .food
            case "progress": route.tab = .progress
            default: route.tab = .today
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
