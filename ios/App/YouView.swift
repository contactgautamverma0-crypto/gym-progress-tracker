import PhotosUI
import SwiftUI

struct YouView: View {
    @Environment(Gym.self) private var gym
    @Environment(Rest.self) private var rest
    @Environment(Social.self) private var social
    @Environment(Route.self) private var route
    @AppStorage("health") private var health = false
    @State private var me: Me? = Shelf.read("me")
    @State private var weighed: Double?
    @State private var leaving = false
    @State private var problem: String?
    @State private var changing: API.Photo?
    @State private var picking = false
    @State private var picked: PhotosPickerItem?
    @State private var cropping: Cropping?

    private struct Cropping: Identifiable {
        var id = UUID()
        var image: UIImage
        var photo: API.Photo
    }

    var body: some View {
        @Bindable var rest = rest
        NavigationStack {
            List {
                Section { header.listRowInsets(EdgeInsets()) }.listRowBackground(Theme.card).listRowSeparator(.hidden)
                Section { about }.listRowBackground(Theme.card)
                Section("Your progress") {
                    link("Records", "trophy.fill") { RecordsView(username: name) }
                    link("Badges", "medal.fill", detail: gym.home.map { "\($0.badges.earned) of \($0.badges.total)" }) { BadgesView() }
                    link("Streak", "flame.fill", detail: gym.home.map { plural($0.streak.days, "day") }) { StreakView() }
                    link("Averages", "chart.bar.fill") { AveragesView() }
                    link("Workouts", "clock.arrow.circlepath") { WorkoutsView() }
                }
                .listRowBackground(Theme.card)
                Section("Friends") {
                    Button { route.open(PhotoStart()) } label: { icon("Make a photo", "camera.fill").frame(maxWidth: .infinity, alignment: .leading).contentShape(.rect) }
                    link("Friends", "person.2.fill", detail: friendsLine) { FriendsView() }
                    if social.on {
                        link("Posts", "photo.on.rectangle.angled") { FeedView() }
                        link("Reactions and comments", "bubble.left.and.bubble.right.fill", detail: (social.home?.news ?? 0) > 0 ? "\(social.home?.news ?? 0) new" : nil) { NewsView() }
                    }
                    link("See your profile like they do", "eye.fill") { ProfileView(username: name) }
                }
                .listRowBackground(Theme.card)
                Section("Training") {
                    link("Weekly plan", "calendar") { PlanView() }
                    link("Cardio", "figure.run") { CardioView() }
                    Picker(selection: $rest.length) {
                        ForEach(Rest.choices, id: \.self) { Text(clock(Double($0))).tag($0) }
                    } label: { icon("Rest between sets", "timer") }
                }
                .listRowBackground(Theme.card)
                if Health.available { healthSection }
                Section {
                    link("Account settings", "gearshape.fill") { AccountView(me: me) { take($0) } }
                    Button { route.touring = true } label: { icon("Take the tour", "sparkles").frame(maxWidth: .infinity, alignment: .leading).contentShape(.rect) }
                    website("Privacy", "hand.raised", "privacy")
                    website("Terms", "doc.text", "terms")
                    website("Credits", "heart", "credits")
                    Button("Sign out", role: .destructive) { leaving = true }
                } footer: {
                    Text("Exercise pictures: [Exercise data by RepDB (repdb.co)](https://repdb.co)\nVersion \(version)").font(.spot(13, relativeTo: .footnote))
                }
                .listRowBackground(Theme.card)
            }
            .font(.spot(17))
            .scrollContentBackground(.hidden)
            .screen()
            .navigationTitle("You")
            .task(id: gym.edits) { await load() }
            .task { if health { weighed = await Health.latestWeight() } }
            .refreshable { await load(); await gym.refresh() }
            .photosPicker(isPresented: $picking, selection: $picked, matching: .images)
            .onChange(of: picked) { _, now in if let now { open(now) } }
            .sheet(item: $cropping) { crop in
                let banner = crop.photo == .banner
                CropView(image: crop.image, ratio: banner ? 2 : 1, round: !banner, title: banner ? "Your banner" : "Your picture") { part in await save(crop, part) }
            }
            .confirmationDialog("Sign out?", isPresented: $leaving, titleVisibility: .visible) {
                Button("Sign out", role: .destructive) { Task { await gym.signOut() } }
            } message: {
                Text(gym.outbox.isEmpty
                    ? "Your workouts stay in your account."
                    : "\(plural(gym.outbox.count, "set")) still to send will be lost. Go online first to keep them.")
            }
        }
    }

    private var version: String { Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "" }

    // MARK: Your profile

    private var header: some View {
        VStack(spacing: 0) {
            ZStack {
                if let banner = me?.banner {
                    Picture(path: banner, size: 440) { Theme.raised }
                } else {
                    Image("Plates").resizable().scaledToFill()
                }
            }
            .frame(maxWidth: .infinity).frame(height: 168).clipped()
            .overlay { LinearGradient(colors: [.clear, Theme.card], startPoint: UnitPoint(x: 0.5, y: 0.45), endPoint: .bottom) }
            .accessibilityHidden(true)
            .overlay(alignment: .topTrailing) {
                edit(.banner, has: me?.banner != nil) {
                    Label(me?.banner == nil ? "Add banner" : "Banner", systemImage: "photo").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                        .padding(.horizontal, 14).frame(minHeight: 44).background(Theme.background.opacity(0.75), in: .capsule)
                }
                .padding(12)
            }
            FaceView(name: name, picture: me?.picture, plate: me?.plate ?? gym.home?.user.plate, letter: me?.letter ?? gym.home?.user.letter, size: 116)
                .padding(4).overlay { Circle().stroke(Theme.lime, lineWidth: 3) }
                .background(Theme.card, in: .circle)
                .overlay(alignment: .bottomTrailing) {
                    edit(.picture, has: me?.picture != nil) {
                        Image(systemName: "camera.fill").font(.system(size: 16, weight: .bold)).foregroundStyle(Theme.onLime)
                            .frame(width: 44, height: 44).background(Theme.lime, in: .circle).overlay { Circle().stroke(Theme.card, lineWidth: 3) }
                    }
                    .accessibilityLabel("Change your picture").offset(x: 6, y: 4)
                }
                .padding(.top, -76)
            Text(name).font(.spot(31, .black, relativeTo: .title)).tracking(-1).foregroundStyle(Theme.text).padding(.top, 11).lineLimit(1).minimumScaleFactor(0.6)
            if let me { Text("Training here since \(Day.inWords(me.since))").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet) }
            if let home = gym.home {
                HStack(spacing: 0) {
                    count(home.workoutCount, home.workoutCount == 1 ? "Workout" : "Workouts")
                    Divider().overlay(Theme.line).frame(height: 40)
                    count(home.streak.best, "Best streak")
                    Divider().overlay(Theme.line).frame(height: 40)
                    count(home.badges.earned, home.badges.earned == 1 ? "Badge" : "Badges")
                }
                .padding(.vertical, 18)
            }
        }
        .frame(maxWidth: .infinity)
    }

    private var name: String { me?.username ?? gym.home?.user.username ?? "" }

    private func count(_ number: Int, _ words: String) -> some View {
        VStack(spacing: 1) {
            Text(Double(number).whole).font(.spot(26, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
            Text(words).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
        .frame(maxWidth: .infinity).accessibilityElement(children: .combine)
    }

    /// Straight to your photos, or a choice when there's already one to take away.
    @ViewBuilder private func edit(_ photo: API.Photo, has: Bool, @ViewBuilder label: () -> some View) -> some View {
        if has {
            Menu {
                Button("Choose a photo", systemImage: "photo.on.rectangle") { pick(photo) }
                Button("Remove it", systemImage: "trash", role: .destructive) { remove(photo) }
            } label: { label() }
                .buttonStyle(.plain)
        } else {
            Button { pick(photo) } label: { label() }.buttonStyle(.plain)
        }
    }

    @ViewBuilder private var about: some View {
        NavigationLink { DetailsView { take($0) } } label: {
            VStack(alignment: .leading, spacing: 12) {
                HStack {
                    Label(goal ?? "Set your goal", systemImage: "target").font(.spot(18, .black)).foregroundStyle(Theme.text)
                    Spacer()
                    Text("Edit").font(.spot(16, .bold)).foregroundStyle(Theme.lime)
                }
                if let details = me?.details {
                    HStack(alignment: .top) {
                        fact("Weight", details.bodyweight.map { "\($0.plain) kg" })
                        fact("Height", details.heightFeet.map { "\($0.plain)′\((details.heightInches ?? 0).plain)″" })
                        fact("Age", details.age?.plain)
                        fact("Lifting", lifting(details))
                    }
                }
                Text(me?.plan == nil ? "Add your goal, weight, height, age and activity to get a daily calorie target. Only you see these." : "Only you see these.")
                    .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            .padding(.vertical, 6)
        }
        .accessibilityIdentifier("details")
    }

    private var friendsLine: String? { social.home.map { home in home.rivals.isEmpty ? "Add one" : plural(home.rivals.count + home.more, "friend") } }

    private var goal: String? { me.flatMap { me in me.choices.goal.first { $0.key == me.details.goal }?.name } }

    private func fact(_ name: String, _ value: String?) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(name).font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet)
            Text(value ?? "–").font(.spot(17, .black)).foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.7)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private func lifting(_ details: Me.Details) -> String? {
        guard let years = details.liftingYears else { return nil }
        return years > 0 ? "\(years.plain) yr\(years == 1 ? "" : "s")" : "\((details.liftingMonths ?? 0).plain) mo"
    }

    // MARK: Rows

    private func icon(_ name: String, _ icon: String) -> some View {
        Label { Text(name).foregroundStyle(Theme.text) } icon: { Image(systemName: icon).foregroundStyle(Theme.lime) }
    }

    private func link(_ name: String, _ symbol: String, detail: String? = nil, @ViewBuilder _ page: @escaping () -> some View) -> some View {
        NavigationLink(destination: page) {
            HStack {
                icon(name, symbol)
                Spacer(minLength: 6)
                if let detail { Text(detail).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet) }
            }
        }
    }

    private func website(_ name: String, _ symbol: String, _ path: String) -> some View {
        Link(destination: gym.server.appendingPathComponent(path)) {
            HStack {
                icon(name, symbol)
                Spacer()
                Image(systemName: "arrow.up.right").font(.footnote.bold()).foregroundStyle(Theme.quiet)
            }
        }
    }

    private var healthSection: some View {
        Section {
            Toggle("Save workouts to Apple Health", isOn: Binding(get: { health }, set: turn)).tint(Theme.lime)
            if health, let weighed, weighed != gym.home?.user.bodyweight {
                Button("Use my weight from Health: \(weighed.plain) kg") { Task { await gym.use(bodyweight: weighed); await load() } }
            }
            if let problem { Text(problem).font(.spot(15)).foregroundStyle(Theme.flame) }
        } header: {
            Text("Apple Health")
        } footer: {
            Text("Heart rate and everything else from Health stays on this phone. Your weight is only sent to your account if you tap to use it.")
                .font(.spot(13, relativeTo: .footnote))
        }
        .listRowBackground(Theme.card)
    }

    // MARK: Changes

    private func load() async {
        guard let fresh = try? await gym.api.me() else { return }
        take(fresh)
    }

    private func take(_ fresh: Me) {
        me = fresh
        Shelf.write("me", fresh)
    }

    private func pick(_ photo: API.Photo) {
        changing = photo
        picked = nil
        picking = true
    }

    private func open(_ item: PhotosPickerItem) {
        guard let photo = changing else { return }
        Task {
            if let data = try? await item.loadTransferable(type: Data.self), let image = await Photos.open(data) {
                cropping = Cropping(image: image, photo: photo)
            } else {
                gym.say("That photo didn't open. Try another one.", .problem)
            }
        }
    }

    private func save(_ crop: Cropping, _ part: CGRect) async -> Bool {
        let banner = crop.photo == .banner
        guard let jpeg = await Photos.jpeg(crop.image, part: part, width: banner ? 1280 : 640, ratio: banner ? 2 : 1, most: banner ? 120 * 1024 : 56 * 1024) else {
            gym.say("That photo didn't work. Try another one.", .problem)
            return false
        }
        do {
            take(try await gym.api.save(jpeg, as: crop.photo))
            return true
        } catch {
            gym.meet(error)
            return false
        }
    }

    private func remove(_ photo: API.Photo) {
        Task {
            do { take(try await gym.api.remove(photo)) } catch { gym.meet(error) }
        }
    }

    private func turn(_ on: Bool) {
        problem = nil
        guard on else { health = false; return }
        Task {
            do {
                try await Health.ask()
                health = Health.canSave
                if health { weighed = await Health.latestWeight() } else { problem = "Turn on Workouts for Spot Me Bro in the Health app, under Sharing, then Apps." }
            } catch {
                problem = "Apple Health didn't open. Try again."
            }
        }
    }
}
