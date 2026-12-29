import SwiftUI

/// One post: who and when, the picture or the records, what they said, and reactions.
struct PostCard: View {
    @Environment(Social.self) private var social
    var post: Post
    /// On its own page, where the picture doesn't open anything.
    var open = false
    var left: () -> Void = {}

    var body: some View {
        let post = social.now(post)
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 0) {
                NavigationLink { ProfileView(username: post.person.username) } label: {
                    HStack(spacing: 11) {
                        FaceView(person: post.person, size: 40)
                        VStack(alignment: .leading, spacing: 1) {
                            Text(post.yours ? "You" : post.person.username).font(.spot(16, .black)).foregroundStyle(Theme.text)
                            Text(post.when + (post.title.isEmpty || !post.records.isEmpty ? "" : ", \(post.title.lowercased())")).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                        }
                    }
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                Spacer(minLength: 0)
                PostMenu(post: post, left: left)
            }
            .padding(.leading, 14).padding(.trailing, 5).padding(.vertical, 8)
            if let picture = post.picture {
                if open { photo(picture, post) } else { NavigationLink { PostView(id: post.id, post: post) } label: { photo(picture, post) }.buttonStyle(.plain) }
            }
            ForEach(post.records, id: \.self) { RecordShared(record: $0).padding(.horizontal, 14).padding(.top, 4) }
            if !post.caption.isEmpty { Text(post.caption).font(.spot(17)).foregroundStyle(Theme.text).padding(.horizontal, 15).padding(.top, 13) }
            HStack(spacing: 7) {
                Reactions(post: post)
                Spacer(minLength: 0)
                if !open {
                    NavigationLink { PostView(id: post.id, post: post) } label: {
                        Label(post.comments == 0 ? "" : "\(post.comments)", systemImage: "bubble.right").font(.spot(16, .bold)).foregroundStyle(Theme.quiet).frame(minWidth: 44, minHeight: 44).contentShape(.rect)
                    }
                    .buttonStyle(.plain).accessibilityLabel(post.comments == 0 ? "Comment" : plural(post.comments, "comment"))
                }
            }
            .padding(.horizontal, 12).padding(.vertical, 10)
        }
        .background(Theme.card, in: .rect(cornerRadius: 24))
    }

    private func photo(_ path: String, _ post: Post) -> some View {
        Picture(path: path, size: 440) { Theme.raised }
            .aspectRatio(CGFloat(max(1, post.width)) / CGFloat(max(1, post.height)), contentMode: .fit)
            .clipped().contentShape(.rect)
            .accessibilityElement().accessibilityLabel("\(post.yours ? "Your" : post.person.username + "'s") photo\(post.title.isEmpty ? "" : ": " + post.title)")
    }
}

extension FaceView {
    init(person: Person, size: CGFloat) { self.init(name: person.username, picture: person.picture, plate: person.plate, letter: person.letter, size: size) }
}

/// The emoji to react with. Tap the one you picked to take it back.
struct Reactions: View {
    @Environment(Social.self) private var social
    var post: Post
    var big = false

    var body: some View {
        HStack(spacing: big ? 10 : 6) {
            ForEach(Reaction.allCases) { kind in
                let mine = post.mine == kind.rawValue, count = post.counts[kind.rawValue] ?? 0
                Button { Task { await social.react(kind, to: post) } } label: {
                    HStack(spacing: 5) {
                        Text(kind.emoji).font(.system(size: big ? 25 : 18))
                        if count > 0, !big { Text("\(count)").font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(mine ? Theme.lime : Theme.text) }
                    }
                    .frame(minWidth: big ? 52 : 44, minHeight: big ? 52 : 42)
                    .padding(.horizontal, count > 0 && !big ? 5 : 0)
                    .background(mine ? Theme.lime.opacity(0.2) : big ? Theme.background.opacity(0.65) : Theme.raised, in: .capsule)
                    .overlay { Capsule().strokeBorder(mine ? Theme.lime : .clear, lineWidth: 1.5) }
                    .contentShape(.capsule)
                }
                .buttonStyle(.plain)
                .accessibilityLabel(count > 0 ? "\(kind.name), \(count)" : kind.name).accessibilityAddTraits(mine ? .isSelected : [])
            }
        }
        .sensoryFeedback(.selection, trigger: post.mine)
    }
}

/// Delete your own, or report or block someone else's.
struct PostMenu: View {
    @Environment(Social.self) private var social
    var post: Post
    var left: () -> Void = {}
    @State private var deleting = false
    @State private var blocking = false
    @State private var reporting = false

    var body: some View {
        Menu {
            if post.yours {
                Button("Delete", systemImage: "trash", role: .destructive) { deleting = true }
            } else {
                Button("Report", systemImage: "flag") { reporting = true }
                Button("Block \(post.person.username)", systemImage: "nosign", role: .destructive) { blocking = true }
            }
        } label: { IconLabel(icon: "ellipsis").foregroundStyle(Theme.quiet) }
            .accessibilityLabel("More about this \(post.story ? "story" : "post")")
            .confirmationDialog("Delete this \(post.story ? "story" : "post")?", isPresented: $deleting, titleVisibility: .visible) {
                Button("Delete", role: .destructive) { Task { await social.delete(post); left() } }
            } message: { Text("It'll be gone for everyone. You can't undo this.") }
            .confirmationDialog("Block \(post.person.username)?", isPresented: $blocking, titleVisibility: .visible) {
                Button("Block", role: .destructive) { Task { if await social.block(post.person) { left() } } }
            } message: { Text("You'll stop sharing with each other, and won't see each other's posts or comments. They aren't told.") }
            .sheet(isPresented: $reporting) { ReportView(kind: "post", id: post.id, person: post.person, what: post.story ? "story" : "post", done: left) }
    }
}

struct RecordShared: View {
    var record: Post.Record

    var body: some View {
        HStack(spacing: 13) {
            LiftPicture(path: record.picture, size: 62)
            VStack(alignment: .leading, spacing: 2) {
                Label("New record", systemImage: "trophy.fill").font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(Theme.lime)
                Text(record.name).font(.spot(17, .black)).foregroundStyle(Theme.text)
                Text(record.best).font(.spot(16)).foregroundStyle(Theme.quiet)
            }
            Spacer(minLength: 0)
            VStack(alignment: .trailing, spacing: 0) {
                Text("+\(record.gain) kg").font(.spot(18, .black)).foregroundStyle(Theme.lime)
                Text("est. max").font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet)
            }
        }
        .padding(12).background(Theme.raised.opacity(0.7), in: .rect(cornerRadius: 18))
        .accessibilityElement(children: .combine)
    }
}

/// Posts from you and your friends, or from one person. Older ones load as you scroll.
struct FeedView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    var person: Person?
    @State private var posts: [Post]?
    @State private var more = false
    @State private var friends: [String] = []
    @State private var loading = false
    @State private var problem: String?

    var body: some View {
        ScrollView {
            LazyVStack(spacing: 14) {
                if let posts {
                    let shown = posts.filter { !social.gone($0) }
                    if shown.isEmpty {
                        Card {
                            VStack(alignment: .leading, spacing: 8) {
                                Text("Nothing here yet").font(.spot(21, .black, relativeTo: .title3)).foregroundStyle(Theme.text)
                                Text(friends.isEmpty ? "Posts are between friends, so add a friend and ask them to share back." : "Posts from you and \(listed(friends)) show up here.").font(.spot(17)).foregroundStyle(Theme.quiet)
                                if friends.isEmpty { NavigationLink("Friends") { FriendsView() }.buttonStyle(BigButton()).padding(.top, 6) }
                            }
                        }
                    }
                    ForEach(shown) { post in
                        PostCard(post: post).onAppear { if post.id == posts.last?.id, more { Task { await load(before: post.id) } } }
                    }
                    if loading { ProgressView().padding(20) }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .refreshable { await load() }
        .screen()
        .navigationTitle(person.map { "\($0.username)'s posts" } ?? "Posts").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func load(before: Int? = nil) async {
        guard !loading else { return }
        loading = true
        defer { loading = false }
        do {
            let page = try await social.api.feed(by: person?.username, before: before)
            social.take(page.posts)
            posts = (before == nil ? [] : posts ?? []) + page.posts
            more = page.more
            friends = page.friends
        } catch {
            if posts == nil { problem = error.localizedDescription } else { gym.meet(error) }
        }
    }
}

/// A post with what people have said about it.
struct PostView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var id: Int
    @State var post: Post? = nil
    @State private var comments: [Comment]?
    @State private var words = ""
    @State private var sending = false
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                if let post {
                    PostCard(post: post, open: true) { dismiss() }
                    SectionTitle(words: "Comments").padding(.top, 8)
                    if let comments {
                        if comments.isEmpty { Text("No comments yet.").font(.spot(17)).foregroundStyle(Theme.quiet) }
                        ForEach(comments) { item in CommentRow(comment: item) { await load() } }
                    } else {
                        ProgressView().frame(maxWidth: .infinity)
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
        .safeAreaInset(edge: .bottom) { if post != nil { SayBox(prompt: "Say something", words: $words, sending: sending, send: send).padding(12).column().background(Theme.background) } }
        .navigationTitle(post.map { $0.yours ? "Your post" : "\($0.person.username)'s post" } ?? "Post").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func load() async {
        do { take(try await social.api.post(id)) } catch {
            problem = error.localizedDescription
            if post != nil, case Problem.said = error { gym.meet(error); dismiss() }
        }
    }

    private func take(_ talk: PostTalk) {
        social.update(talk.post)
        post = talk.post
        comments = talk.comments
    }

    private func send() {
        sending = true
        Task {
            defer { sending = false }
            do {
                take(try await social.api.comment(words, on: id))
                words = ""
            } catch {
                gym.meet(error)
            }
        }
    }
}

struct SayBox: View {
    var prompt: String
    @Binding var words: String
    var sending: Bool
    /// Told when the keyboard opens and closes.
    var typing: (Bool) -> Void = { _ in }
    var send: () -> Void
    @FocusState private var focused: Bool

    var body: some View {
        HStack(spacing: 8) {
            TextField(prompt, text: $words, axis: .vertical).lineLimit(1...4).focused($focused).font(.spot(17)).foregroundStyle(Theme.text)
                .padding(.horizontal, 17).padding(.vertical, 13).background(Theme.raised, in: .rect(cornerRadius: 24)).accessibilityIdentifier("say")
                .onChange(of: words) { _, now in if now.count > 300 { words = String(now.prefix(300)) } }
                .onChange(of: focused) { _, now in typing(now) }
            Button(action: send) {
                Image(systemName: "arrow.up").font(.system(size: 18, weight: .bold)).foregroundStyle(Theme.onLime).frame(width: 46, height: 46).background(Theme.lime, in: .circle)
            }
            .buttonStyle(.plain).disabled(empty || sending).opacity(empty ? 0.4 : 1).accessibilityLabel("Send").accessibilityIdentifier("send")
        }
    }

    private var empty: Bool { words.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty }
}

struct CommentRow: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    var comment: Comment
    var changed: () async -> Void
    @State private var deleting = false
    @State private var blocking = false
    @State private var reporting = false

    var body: some View {
        HStack(alignment: .top, spacing: 11) {
            FaceView(person: comment.person, size: 36)
            VStack(alignment: .leading, spacing: 2) {
                HStack(spacing: 7) {
                    Text(comment.yours ? "You" : comment.person.username).font(.spot(15, .black, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                    Text(comment.when).font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet)
                }
                Text(comment.words).font(.spot(17)).foregroundStyle(Theme.text)
            }
            .accessibilityElement(children: .combine)
            Spacer(minLength: 0)
            Menu {
                if comment.canDelete { Button("Delete", systemImage: "trash", role: .destructive) { deleting = true } }
                if !comment.yours {
                    Button("Report", systemImage: "flag") { reporting = true }
                    Button("Block \(comment.person.username)", systemImage: "nosign", role: .destructive) { blocking = true }
                }
            } label: { IconLabel(icon: "ellipsis", size: 15).foregroundStyle(Theme.quiet) }
                .accessibilityLabel("More about this comment")
        }
        .confirmationDialog("Delete this comment?", isPresented: $deleting, titleVisibility: .visible) {
            Button("Delete", role: .destructive) {
                Task {
                    do { try await social.api.delete(comment: comment.id) } catch { gym.meet(error) }
                    await changed()
                }
            }
        } message: { Text("It'll be gone for everyone. You can't undo this.") }
        .confirmationDialog("Block \(comment.person.username)?", isPresented: $blocking, titleVisibility: .visible) {
            Button("Block", role: .destructive) { Task { if await social.block(comment.person) { await changed() } } }
        } message: { Text("You'll stop sharing with each other, and won't see each other's posts or comments. They aren't told.") }
        .sheet(isPresented: $reporting) { ReportView(kind: "comment", id: comment.id, person: comment.person, what: "comment") { Task { await changed() } } }
    }
}

/// What's wrong with a post or comment, sent to whoever runs the website.
struct ReportView: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var kind: String
    var id: Int
    var person: Person
    var what: String
    var done: () -> Void = {}
    @State private var reason: String?
    @State private var block = false
    @State private var sending = false
    @State private var problem: String?

    private static let reasons = [
        ("nude", "Nudity or sexual content"), ("mean", "Bullying, hate or threats"), ("harm", "Self-harm, or dangerous advice"),
        ("fake", "Pretending to be someone else"), ("other", "Something else"),
    ]

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Text("What's wrong with it? \(person.username) won't know it was you.").font(.spot(18)).foregroundStyle(Theme.text)
                    VStack(spacing: 0) {
                        ForEach(Self.reasons, id: \.0) { key, name in
                            Button { reason = key } label: {
                                HStack {
                                    Text(name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                    Spacer()
                                    Image(systemName: reason == key ? "checkmark.circle.fill" : "circle").font(.system(size: 23)).foregroundStyle(reason == key ? Theme.lime : Theme.line)
                                }
                                .padding(.horizontal, 16).frame(minHeight: 54).contentShape(.rect)
                            }
                            .buttonStyle(.plain).accessibilityAddTraits(reason == key ? .isSelected : [])
                        }
                    }
                    .background(Theme.card, in: .rect(cornerRadius: 22))
                    Card { Toggle("Block \(person.username) too", isOn: $block).font(.spot(17, .bold)).foregroundStyle(Theme.text).tint(Theme.lime) }
                    Text("The person who runs Spot Me Bro looks at reports and can take things down. If someone is in danger, call 000 in Australia or your local emergency number.")
                        .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                }
                .padding(16).column()
            }
            .screen()
            .footer {
                if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                Button("Send report", action: send).buttonStyle(BigButton()).disabled(reason == nil || sending)
            }
            .navigationTitle("Report \(person.username)'s \(what)").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
        .presentationBackground(Theme.background)
    }

    private func send() {
        guard let reason else { return }
        sending = true
        Task {
            defer { sending = false }
            do {
                try await social.api.report(kind, id, reason: reason, block: block)
                gym.say(block ? "Reported, and \(person.username) is blocked. Thanks for saying something." : "Reported. Thanks for saying something.")
                await social.refresh()
                dismiss()
                if block { done() }
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// Reactions to and comments on your things.
struct NewsView: View {
    @Environment(Social.self) private var social
    @State private var news: [NewsItem]?
    @State private var problem: String?
    @State private var watching = false

    var body: some View {
        ScrollView {
            LazyVStack(spacing: 8) {
                if let news {
                    if news.isEmpty { Text("When friends react or comment, you'll see it here.").font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 60) }
                    ForEach(news, id: \.self) { item in
                        if item.story { Button { watching = true } label: { row(item) }.buttonStyle(.plain) } else { NavigationLink { PostView(id: item.post) } label: { row(item) }.buttonStyle(.plain) }
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle("Reactions and comments").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
        .fullScreenCover(isPresented: $watching) { StoriesView(username: nil) }
    }

    private func row(_ item: NewsItem) -> some View {
        HStack(spacing: 12) {
            FaceView(person: item.person, size: 42)
            VStack(alignment: .leading, spacing: 2) {
                (Text(item.person.username).font(.spot(16, .black)) + Text(" " + did(item)).font(.spot(16))).foregroundStyle(Theme.text).multilineTextAlignment(.leading)
                Text(item.when).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            }
            Spacer(minLength: 0)
            if item.new { Circle().fill(Theme.lime).frame(width: 9, height: 9).accessibilityLabel("New") }
        }
        .padding(13).background(item.new ? Theme.limeSoft : Theme.card, in: .rect(cornerRadius: 20)).contentShape(.rect)
    }

    private func did(_ item: NewsItem) -> String {
        if !item.words.isEmpty { return "\(item.story ? "replied to your story" : "commented"): \(item.words)" }
        return "reacted \(item.reaction.flatMap(Reaction.init(rawValue:))?.emoji ?? "") to your \(item.story ? "story" : "post")"
    }

    private func load() async {
        do {
            news = try await social.api.news()
            await social.refresh()
        } catch {
            problem = error.localizedDescription
        }
    }
}
