import SwiftUI

/// The people you share with and who share with you, with how you're doing against each of them.
struct FriendsView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    @State private var list: FriendList? = Shelf.read("friends")
    @State private var typed = ""
    @State private var wrong: String?
    @State private var working = false
    @State private var problem: String?
    @State private var removing: Person?
    @State private var stopping: Person?
    @State private var turningOff = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                if let list {
                    Text("Compare your lifts with the people you train with. Your bodyweight and height always stay private.").font(.spot(17)).foregroundStyle(Theme.quiet)
                    if list.theirs.isEmpty {
                        Card {
                            VStack(alignment: .leading, spacing: 10) {
                                Text("Nobody has shared their progress with you yet. Ask the people you train with to share with your username:").font(.spot(17)).foregroundStyle(Theme.text)
                                ShareLink(item: "Add me on Spot Me Bro. My username is \(list.username). \(gym.server.absoluteString)") {
                                    Label(list.username, systemImage: "square.and.arrow.up").font(.spot(18, .black)).foregroundStyle(Theme.lime).frame(minHeight: 44)
                                }
                            }
                        }
                    } else {
                        SectionTitle(words: "Shared with you").padding(.top, 8)
                        ForEach(list.theirs) { sharer($0) }
                    }
                    SectionTitle(words: "Share your progress").padding(.top, 14)
                    share(list)
                    if !list.mine.isEmpty {
                        SectionTitle(words: "You share with").padding(.top, 14)
                        VStack(spacing: 0) { ForEach(list.mine) { viewer($0) } }.background(Theme.card, in: .rect(cornerRadius: 22))
                    }
                    if list.state != "young" {
                        SectionTitle(words: "Stories and posts").padding(.top, 14)
                        feed(list)
                    }
                    if !list.blocked.isEmpty {
                        SectionTitle(words: "Blocked").padding(.top, 14)
                        VStack(spacing: 0) {
                            ForEach(list.blocked) { person in
                                HStack(spacing: 12) {
                                    FaceView(person: person, size: 38)
                                    Text(person.username).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                    Spacer()
                                    Button("Unblock") { change("Unblocked \(person.username). You'll need to share with each other again.") { try await social.api.unblock(person.username) } }.buttonStyle(ChipStyle(resting: Theme.raised))
                                }
                                .padding(.horizontal, 14).padding(.vertical, 8)
                            }
                        }
                        .background(Theme.card, in: .rect(cornerRadius: 22))
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .scrollDismissesKeyboard(.interactively)
        .refreshable { await load() }
        .screen()
        .navigationTitle("Friends").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
        .confirmationDialog("Remove \(removing?.username ?? "")?", isPresented: Binding { removing != nil } set: { if !$0 { removing = nil } }, titleVisibility: .visible, presenting: removing) { person in
            Button("Remove", role: .destructive) { change("Removed \(person.username)") { try await social.api.remove(friend: person.username) } }
        } message: { person in Text("You'll stop seeing \(person.username)'s progress. They can share it with you again later.") }
        .confirmationDialog("Stop sharing with \(stopping?.username ?? "")?", isPresented: Binding { stopping != nil } set: { if !$0 { stopping = nil } }, titleVisibility: .visible, presenting: stopping) { person in
            Button("Stop sharing", role: .destructive) { change("Stopped sharing with \(person.username)") { try await social.api.stopSharing(with: person.username) } }
        } message: { person in Text("\(person.username) won't see your progress any more.") }
        .confirmationDialog("Turn off stories and posts?", isPresented: $turningOff, titleVisibility: .visible) {
            Button("Turn off", role: .destructive) { change("Stories and posts are off, and everything you shared is deleted.") { try await social.api.leaveFeed(); return try await social.api.friends() } }
        } message: { Text("Your stories, posts, comments and reactions will be deleted. You can't undo this.") }
    }

    private func sharer(_ item: FriendList.Sharer) -> some View {
        HStack(spacing: 0) {
            NavigationLink { ProfileView(username: item.person.username) } label: {
                HStack(spacing: 13) {
                    FaceView(person: item.person, size: 48)
                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 7) {
                            Text(item.person.username).font(.spot(17, .black)).foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.75)
                            if item.person.demo { Text("Demo").font(.spot(12, .bold, relativeTo: .caption)).foregroundStyle(Theme.quiet).padding(.horizontal, 8).padding(.vertical, 3).background(Theme.raised, in: .capsule).fixedSize() }
                        }
                        Text(item.score.map { $0.started ? "\($0.verdict), \($0.mine)–\($0.theirs)" : $0.verdict } ?? "Sharing since \(Day.inWords(item.since))")
                            .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                    }
                    .layoutPriority(1)
                    Spacer(minLength: 0)
                    Text("Compare").font(.spot(15, .bold)).foregroundStyle(Theme.onLime).padding(.horizontal, 14).frame(minHeight: 40).background(Theme.lime, in: .capsule).fixedSize()
                }
                .contentShape(.rect)
            }
            .buttonStyle(.plain).accessibilityIdentifier("compare-\(item.person.username)")
            Menu { Button("Remove \(item.person.username)", systemImage: "person.badge.minus", role: .destructive) { removing = item.person } } label: { IconLabel(icon: "ellipsis").foregroundStyle(Theme.quiet) }
                .accessibilityLabel("More about \(item.person.username)")
        }
        .padding(.leading, 13).padding(.trailing, 3).padding(.vertical, 11).background(Theme.card, in: .rect(cornerRadius: 22))
    }

    private func share(_ list: FriendList) -> some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                HStack(spacing: 9) {
                    TextField("Their username", text: $typed).textInputAutocapitalization(.never).autocorrectionDisabled().submitLabel(.send).onSubmit { add() }
                        .font(.spot(17)).foregroundStyle(Theme.text).padding(.horizontal, 15).frame(minHeight: 50).background(Theme.raised, in: .rect(cornerRadius: 15)).accessibilityIdentifier("friend-name")
                    Button("Share", action: add).font(.spot(17, .bold)).foregroundStyle(Theme.onLime).padding(.horizontal, 20).frame(minHeight: 50).background(Theme.lime, in: .rect(cornerRadius: 15))
                        .buttonStyle(.plain).disabled(working).accessibilityIdentifier("share-with")
                }
                if let wrong { Text(wrong).font(.spot(15, .bold)).foregroundStyle(Theme.flame) }
                Text("They'll see your lifts, records, badges, progress charts and the days you trained. Sharing works one way, so to see theirs, they share with you too.\(list.state == "on" ? " Once you both do, you see each other's stories and posts." : "")")
                    .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
        }
    }

    private func viewer(_ item: FriendList.Viewer) -> some View {
        HStack(spacing: 12) {
            FaceView(person: item.person, size: 38)
            VStack(alignment: .leading, spacing: 1) {
                Text(item.person.username).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                Text(item.both ? "Since \(Day.inWords(item.since))" : "Hasn't shared back yet").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            }
            Spacer()
            Button("Stop") { stopping = item.person }.buttonStyle(ChipStyle(resting: Theme.raised)).accessibilityLabel("Stop sharing with \(item.person.username)")
        }
        .padding(.horizontal, 14).padding(.vertical, 9)
    }

    private func feed(_ list: FriendList) -> some View {
        Card {
            HStack(spacing: 12) {
                Text(list.state == "on" ? "On. Friends who share with you too can see what you post." : "Off. Turn them on to share photos and records with friends.").font(.spot(16)).foregroundStyle(Theme.text)
                Spacer(minLength: 0)
                if list.state == "on" {
                    Button("Turn off") { turningOff = true }.buttonStyle(ChipStyle(resting: Theme.raised)).fixedSize()
                } else {
                    NavigationLink("Turn on") { JoinFeedView() }.buttonStyle(ChipStyle(on: true)).fixedSize()
                }
            }
        }
    }

    // MARK: Changes

    private func load() async {
        problem = nil
        do { take(try await social.api.friends()) } catch { problem = error.localizedDescription }
    }

    private func take(_ fresh: FriendList) {
        list = fresh
        Shelf.write("friends", fresh)
    }

    private func add() {
        let name = typed.trimmingCharacters(in: .whitespaces)
        guard !working else { return }
        working = true
        wrong = nil
        Task {
            defer { working = false }
            do {
                take(try await social.api.share(with: name))
                typed = ""
                gym.say("\(name) can now see your progress")
                await social.refresh()
            } catch {
                wrong = error.localizedDescription
            }
        }
    }

    private func change(_ words: String, _ make: @escaping () async throws -> FriendList) {
        Task {
            do {
                take(try await make())
                gym.say(words)
                await social.refresh()
            } catch {
                gym.meet(error)
            }
        }
    }
}

/// What stories and posts are, and turning them on.
struct JoinFeedView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    @State private var me: Me? = Shelf.read("me")
    @State private var age: Double?
    @State private var agreed = false
    @State private var working = false
    @State private var problem: String?
    @State private var young = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                Text("Share your workout photos and records with friends, inside the app.").font(.spot(18)).foregroundStyle(Theme.quiet)
                if young {
                    Card { Text(problem ?? "Stories and posts are for people 16 and over. The rest of the app works the same.").font(.spot(17)).foregroundStyle(Theme.text) }
                } else {
                    Card {
                        VStack(alignment: .leading, spacing: 16) {
                            point("person.2.fill", "Only friends see them.", "That's people you share with who share with you too.")
                            point("clock.fill", "Stories go after 24 hours.", "Posts stay until you delete them.")
                            point("lock.fill", "Nothing is shared for you.", "You choose each time.")
                            point("flag.fill", "You can report or block", "anyone who isn't being friendly.")
                        }
                    }
                    if me?.details.age == nil {
                        Card {
                            HStack {
                                VStack(alignment: .leading, spacing: 1) {
                                    Text("Your age").font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                    Text("Only you see this").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                                }
                                Spacer()
                                SmallBox(unit: "years", whole: true, name: "Your age", value: $age).frame(width: 130)
                            }
                        }
                    }
                    Card {
                        Toggle(isOn: $agreed) {
                            Text(LocalizedStringKey("I'll keep it friendly, and only share pictures I'm allowed to. [The rules](\(gym.server.absoluteString)/terms)")).font(.spot(16)).foregroundStyle(Theme.text)
                        }
                        .tint(Theme.lime).accessibilityIdentifier("agree")
                    }
                }
            }
            .padding(16).column()
        }
        .screen()
        .footer {
            if !young {
                if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                Button("Turn on", action: join).buttonStyle(BigButton()).disabled(working).accessibilityIdentifier("turn-on")
                Button("No thanks", action: decline).buttonStyle(BigButton(quiet: true)).disabled(working)
            }
        }
        .navigationTitle("Stories and posts").navigationBarTitleDisplayMode(.inline)
        .task { if let fresh = try? await gym.api.me() { me = fresh } }
    }

    private func point(_ icon: String, _ title: String, _ words: String) -> some View {
        HStack(alignment: .top, spacing: 13) {
            Image(systemName: icon).font(.system(size: 17, weight: .bold)).foregroundStyle(Theme.lime).frame(width: 25)
            (Text(title + " ").font(.spot(17, .black)).foregroundStyle(Theme.text) + Text(words).font(.spot(17)).foregroundStyle(Theme.quiet))
        }
        .accessibilityElement(children: .combine)
    }

    private func join() {
        working = true
        problem = nil
        Task {
            defer { working = false }
            do {
                try await social.api.joinFeed(age: age.map { Int($0) }, agree: agreed)
                await social.refresh()
                gym.say("Stories and posts are on")
                dismiss()
            } catch {
                problem = error.localizedDescription
                await social.refresh()
                young = social.home?.state == "young"
            }
        }
    }

    private func decline() {
        Task {
            do {
                try await social.api.declineFeed()
                await social.refresh()
                dismiss()
            } catch {
                gym.meet(error)
            }
        }
    }
}
