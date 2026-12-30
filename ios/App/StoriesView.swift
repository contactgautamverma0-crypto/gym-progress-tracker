import SwiftUI

/// Stories, full screen. Tap the right to go on, the left to go back, hold to pause, and pull down to close.
struct StoriesView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    /// Whose to start with. Nil is yours.
    var username: String?
    @State private var reels: [Reel]?
    @State private var person = 0
    @State private var at = 0
    @State private var progress = 0.0
    @State private var touched: Date?
    @State private var pulled: CGFloat = 0
    @State private var words = ""
    @State private var replying = false
    @State private var sending = false
    @State private var watchers = false
    @State private var menu = false
    @State private var problem: String?
    @State private var replyProblem: String?
    @State private var typing = false

    static let lasts = 6.0  // seconds each

    private var reel: Reel? { reels.flatMap { $0.indices.contains(person) ? $0[person] : nil } }
    private var item: Reel.Item? { reel.flatMap { $0.items.indices.contains(at) ? $0.items[at] : nil } }
    private var held: Bool { touched != nil || typing || watchers || menu || sending }

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            if let reel, let item {
                VStack(spacing: 0) {
                    bars(reel)
                    head(reel, item)
                    photo(reel, item)
                    foot(reel, item)
                }
            } else if let problem {
                VStack(spacing: 18) {
                    Text(problem).font(.spot(18)).foregroundStyle(Theme.text).multilineTextAlignment(.center)
                    Button("Close") { dismiss() }.buttonStyle(ChipStyle(on: true))
                }
                .padding(30)
            } else {
                ProgressView().tint(.white)
            }
        }
        .offset(y: pulled)
        .environment(\.restHeight, 0)  // the rest timer is underneath
        .preferredColorScheme(.dark)
        .task { await load() }
        .task(id: item?.id) { await play() }
        .sheet(isPresented: $watchers) { if let item { SeenBy(item: item) { await reload() } } }
    }

    // MARK: Parts

    private func bars(_ reel: Reel) -> some View {
        HStack(spacing: 4) {
            ForEach(reel.items.indices, id: \.self) { n in
                Meter(share: n < at ? 1 : n == at ? progress : 0, colour: .white, track: .white.opacity(0.32), height: 3)
            }
        }
        .padding(.horizontal, 12).padding(.top, 8)
    }

    private func head(_ reel: Reel, _ item: Reel.Item) -> some View {
        HStack(spacing: 10) {
            FaceView(person: reel.person, size: 36)
            VStack(alignment: .leading, spacing: 0) {
                Text(reel.yours ? "You" : reel.person.username).font(.spot(16, .black)).foregroundStyle(.white)
                Text(item.post.when + (item.post.left.map { ", \($0)" } ?? "")).font(.spot(13, relativeTo: .caption)).foregroundStyle(.white.opacity(0.75))
            }
            Spacer(minLength: 0)
            PostMenu(post: item.post) { Task { await reload() } }.simultaneousGesture(TapGesture().onEnded { pauseForMenu() })
            Button { dismiss() } label: { IconLabel(icon: "xmark", size: 19) }.buttonStyle(.plain).foregroundStyle(.white).accessibilityLabel("Close")
        }
        .padding(.leading, 14).padding(.trailing, 4).padding(.vertical, 4)
    }

    private func photo(_ reel: Reel, _ item: Reel.Item) -> some View {
        GeometryReader { space in
            ZStack(alignment: .bottom) {
                Picture(path: item.post.picture, size: 860, fit: true) { ProgressView().tint(.white) }
                    .frame(width: space.size.width, height: space.size.height)
                if !item.post.caption.isEmpty {
                    Text(item.post.caption).font(.spot(17, .bold)).foregroundStyle(.white).multilineTextAlignment(.center)
                        .padding(.horizontal, 16).padding(.vertical, 10).background(.black.opacity(0.62), in: .rect(cornerRadius: 16)).padding(16)
                }
            }
            .contentShape(.rect)
            .gesture(
                DragGesture(minimumDistance: 0)
                    .onChanged { touch in
                        if touched == nil { touched = .now }
                        if touch.translation.height > 12 { pulled = touch.translation.height }
                    }
                    .onEnded { touch in
                        let quick = touched.map { Date.now.timeIntervalSince($0) < 0.28 } ?? false
                        touched = nil
                        if typing { pulled = 0; return hideKeyboard() }
                        if pulled > 110 { dismiss(); return }
                        withAnimation(.snappy) { pulled = 0 }
                        guard quick, abs(touch.translation.width) < 24, abs(touch.translation.height) < 24 else { return }
                        if touch.location.x < space.size.width * 0.32 { back() } else { next() }
                    })
        }
        .accessibilityElement()
        .accessibilityLabel("\(reel.yours ? "Your" : reel.person.username + "'s") story, \(at + 1) of \(reel.items.count)\(item.post.caption.isEmpty ? "" : ". " + item.post.caption)")
        .accessibilityAction(named: "Next") { next() }
        .accessibilityAction(named: "Back") { back() }
    }

    @ViewBuilder private func foot(_ reel: Reel, _ item: Reel.Item) -> some View {
        if reel.yours {
            Button { watchers = true } label: {
                Label(seen(item), systemImage: "person.2.fill").font(.spot(16, .bold)).foregroundStyle(.white).frame(maxWidth: .infinity, minHeight: 50).contentShape(.rect)
            }
            .buttonStyle(.plain).padding(.horizontal, 14).padding(.vertical, 8)
        } else {
            VStack(spacing: 11) {
                if let replyProblem {
                    Text(replyProblem).font(.spot(15, .bold)).foregroundStyle(Theme.flame)
                } else if let said = item.replies.last {
                    Text("You said: \(said.words)").font(.spot(15)).foregroundStyle(.white.opacity(0.8)).lineLimit(2)
                }
                Reactions(post: social.now(item.post), big: true)
                SayBox(prompt: "Reply to \(reel.person.username)", words: $words, sending: sending) { typing = $0 } send: { reply(item) }
            }
            .padding(12).column()
        }
    }

    private func seen(_ item: Reel.Item) -> String {
        let seen = item.viewers.isEmpty ? "Nobody has seen this yet" : "Seen by \(item.viewers.count)"
        return item.replies.isEmpty ? seen : "\(seen), \(item.replies.count) \(item.replies.count == 1 ? "reply" : "replies")"
    }

    // MARK: Moving

    private func load() async {
        do {
            let found = try await social.api.stories()
            guard !found.isEmpty else { problem = "That story is over."; return }
            let wanted = username ?? found.first { $0.yours }?.person.username
            reels = found
            person = found.firstIndex { $0.person.username.caseInsensitiveCompare(wanted ?? "") == .orderedSame } ?? 0
            at = found[person].yours ? 0 : found[person].items.firstIndex { !$0.post.seen } ?? 0
        } catch {
            problem = error.localizedDescription
        }
    }

    /// Nothing says when a menu closes again, so it only waits a while.
    private func pauseForMenu() {
        menu = true
        Task {
            try? await Task.sleep(for: .seconds(7))
            menu = false
        }
    }

    /// After something was deleted, or someone was blocked.
    private func reload() async {
        menu = false
        guard let fresh = try? await social.api.stories() else { return }
        let who = reel?.person.username
        reels = fresh
        guard let place = fresh.firstIndex(where: { $0.person.username == who }) else { dismiss(); return }
        person = place
        at = min(at, fresh[place].items.count - 1)
    }

    /// Fills the bar, waiting while you hold it, then goes to the next one.
    private func play() async {
        guard let item, let reel else { return }
        progress = 0
        menu = false
        replyProblem = nil
        if !reel.yours, !item.post.seen { Task { try? await social.api.saw(story: item.post.id) } }
        while progress < 1 {
            try? await Task.sleep(for: .milliseconds(50))
            if Task.isCancelled { return }
            if !held { progress += 0.05 / Self.lasts }
        }
        next()
    }

    private func next() {
        guard let reel, let reels else { return }
        if at + 1 < reel.items.count { at += 1; return }
        // On to the next person with something new. After your own, and at the end, it closes.
        guard !reel.yours, let after = reels.indices.first(where: { $0 > person && !reels[$0].seen && !reels[$0].yours }) else { return close() }
        person = after
        at = reels[after].items.firstIndex { !$0.post.seen } ?? 0
    }

    private func back() {
        if at > 0 { at -= 1 } else { progress = 0 }
    }

    private func close() {
        Task { await social.refresh() }
        dismiss()
    }

    private func reply(_ item: Reel.Item) {
        sending = true
        replyProblem = nil
        Task {
            defer { sending = false }
            do {
                let talk = try await social.api.comment(words, on: item.post.id)
                if let at = reels?[person].items.firstIndex(where: { $0.id == item.id }) { reels?[person].items[at].replies = talk.comments }
                words = ""
                hideKeyboard()
            } catch {
                replyProblem = error.localizedDescription
            }
        }
    }
}

/// Who has seen your story, and what they said.
struct SeenBy: View {
    @Environment(\.dismiss) private var dismiss
    var item: Reel.Item
    var changed: () async -> Void

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if item.viewers.isEmpty { Text("Nobody has seen this yet.").font(.spot(17)).foregroundStyle(Theme.quiet) }
                    ForEach(item.viewers) { viewer in
                        HStack(spacing: 12) {
                            FaceView(person: viewer.person, size: 40)
                            Text(viewer.person.username).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                            Spacer()
                            if let kind = viewer.reaction.flatMap(Reaction.init(rawValue:)) { Text(kind.emoji).font(.system(size: 24)).accessibilityLabel(kind.name) }
                        }
                    }
                    if !item.replies.isEmpty {
                        SectionTitle(words: "Replies").padding(.top, 8)
                        ForEach(item.replies) { reply in CommentRow(comment: reply, changed: changed) }
                    }
                }
                .padding(18).column()
            }
            .screen()
            .navigationTitle("Your story").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
        .presentationDetents([.medium, .large]).sheetPage()
    }
}

/// The row of faces at the top of Today. A lime ring means there's something you haven't seen.
struct StoryRow: View {
    @Environment(Gym.self) private var gym
    var home: FeedHome
    var add: () -> Void
    @State private var watching: Watching?

    private struct Watching: Identifiable {
        var username: String?
        var id: String { username ?? "" }
    }

    var body: some View {
        let mine = home.stories.first(where: \.yours), me = gym.home?.user
        ScrollView(.horizontal) {
            HStack(alignment: .top, spacing: 13) {
                Button { if mine == nil { add() } else { watching = Watching(username: nil) } } label: {
                    face("Your story", ring: mine == nil ? .clear : Theme.lime) { FaceView(name: me?.username ?? "", picture: me?.picture, plate: me?.plate, letter: me?.letter, size: 62) }
                }
                .overlay(alignment: .topTrailing) {
                    Button(action: add) {
                        Image(systemName: "plus").font(.system(size: 13, weight: .black)).foregroundStyle(Theme.onLime).frame(width: 26, height: 26).background(Theme.lime, in: .circle)
                            .overlay { Circle().stroke(Theme.background, lineWidth: 3) }.padding(4).contentShape(.rect)
                    }
                    .offset(x: 3, y: 41).accessibilityLabel("Add to your story").accessibilityIdentifier("add-story")
                }
                ForEach(home.stories.filter { !$0.yours }) { reel in
                    Button { watching = Watching(username: reel.person.username) } label: { face(reel.person.username, ring: reel.seen ? Theme.line : Theme.lime) { FaceView(person: reel.person, size: 62) } }
                        .accessibilityLabel("\(reel.person.username)'s story, \(reel.seen ? "seen" : "new")").accessibilityIdentifier("story-\(reel.person.username)")
                }
            }
            .buttonStyle(.plain)
        }
        .scrollIndicators(.hidden).scrollClipDisabled()
        .fullScreenCover(item: $watching) { StoriesView(username: $0.username) }
    }

    private func face(_ name: String, ring: Color, _ picture: () -> some View) -> some View {
        VStack(spacing: 6) {
            picture().padding(4).overlay { Circle().stroke(ring, lineWidth: 3) }
            Text(name).font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.text).lineLimit(1)
        }
        .frame(width: 74).contentShape(.rect)
    }
}
