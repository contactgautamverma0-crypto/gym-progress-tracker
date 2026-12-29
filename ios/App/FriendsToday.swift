import SwiftUI

/// What stories and posts are, for someone who hasn't turned them on.
struct FeedInvite: View {
    @Environment(Social.self) private var social
    @Environment(Gym.self) private var gym
    var home: FeedHome

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 10) {
                Text("New: stories and posts").font(.spot(19, .black)).foregroundStyle(Theme.text)
                Text("Share your workout photos and records with \(listed(home.friends)). For ages \(home.age) and up.").font(.spot(16)).foregroundStyle(Theme.quiet)
                HStack(spacing: 9) {
                    NavigationLink("Turn on") { JoinFeedView() }.buttonStyle(ChipStyle(on: true))
                    Button("No thanks") {
                        Task {
                            do { try await social.api.declineFeed(); await social.refresh() } catch { gym.meet(error) }
                        }
                    }
                    .buttonStyle(ChipStyle(resting: Theme.raised))
                }
            }
        }
    }
}

/// After a new record: asks before anything is shared.
struct RecordOffer: View {
    @Environment(Social.self) private var social
    @State private var sharing = false

    var body: some View {
        let offers = social.todaysOffers
        if let home = social.home, let first = offers.first, !home.friends.isEmpty {
            VStack(alignment: .leading, spacing: 11) {
                HStack(alignment: .top, spacing: 12) {
                    Image(systemName: "trophy.fill").font(.system(size: 22)).foregroundStyle(Theme.lime)
                    Text((offers.count == 1 ? "New record on \(first.name): \(first.words.replacingOccurrences(of: " kg", with: "\u{a0}kg"))." : "\(offers.count) new records today.") + " Share \(offers.count == 1 ? "it" : "them") with \(listed(home.friends))?")
                        .font(.spot(17, .bold)).foregroundStyle(Theme.text)
                }
                HStack(spacing: 9) {
                    if social.on {
                        Button("Share") {
                            sharing = true
                            Task { await social.shareOffers(); sharing = false }
                        }
                        .buttonStyle(ChipStyle(on: true)).disabled(sharing).accessibilityIdentifier("share-record")
                    } else {
                        NavigationLink("Share") { JoinFeedView() }.buttonStyle(ChipStyle(on: true))
                    }
                    Button("Not now") { withAnimation { social.skipOffers() } }.buttonStyle(ChipStyle(resting: Theme.raised))
                }
            }
            .padding(16).frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.limeSoft, in: .rect(cornerRadius: 22))
            .overlay { RoundedRectangle(cornerRadius: 22).strokeBorder(Theme.lime.opacity(0.4), lineWidth: 1) }
        }
    }
}

/// Your friends' latest posts, and whether anyone's reacted to yours.
struct FromFriends: View {
    @Environment(Social.self) private var social
    var home: FeedHome

    var body: some View {
        let posts = home.posts.filter { !social.gone($0) }
        if home.state == "on", !posts.isEmpty || home.news > 0 {
            VStack(spacing: 11) {
                HStack {
                    SectionTitle(words: "From your friends")
                    NavigationLink { FeedView() } label: { Text("All posts").font(.spot(16, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 44).contentShape(.rect) }.buttonStyle(.plain).fixedSize().accessibilityIdentifier("all-posts")
                }
                if home.news > 0 {
                    NavigationLink { NewsView() } label: { RowLabel(name: home.newsLine, icon: "bubble.left.and.bubble.right.fill") }
                        .buttonStyle(.plain).background(Theme.limeSoft, in: .rect(cornerRadius: 20)).accessibilityIdentifier("news")
                }
                ForEach(posts) { PostCard(post: $0) }
            }
            .padding(.top, 8)
        }
    }
}

/// How you're doing against the people who share with you.
struct RivalsCard: View {
    var home: FeedHome

    var body: some View {
        Card(padding: 0) {
            VStack(alignment: .leading, spacing: 0) {
                if home.rivals.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        Text("Compare with a friend").font(.spot(18, .black)).foregroundStyle(Theme.text)
                        Text(home.waiting.isEmpty ? "See who's ahead on every lift, side by side. Share with each other to start." : "\(listed(home.waiting)) can see your progress. Ask them to share theirs back.")
                            .font(.spot(16)).foregroundStyle(Theme.quiet)
                        NavigationLink { FriendsView() } label: { Label(home.waiting.isEmpty ? "Add a friend" : "Friends", systemImage: "person.badge.plus") }.buttonStyle(BigButton()).padding(.top, 4).accessibilityIdentifier("add-friend")
                    }
                    .padding(16)
                } else {
                    NavigationLink { FriendsView() } label: {
                        HStack {
                            Text("You against your friends").font(.spot(18, .black)).foregroundStyle(Theme.text)
                            Spacer()
                            Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
                        }
                        .padding(.horizontal, 16).padding(.top, 16).padding(.bottom, 8).contentShape(.rect)
                    }
                    .buttonStyle(.plain)
                    ForEach(home.rivals) { rival in
                        NavigationLink { ProfileView(username: rival.person.username) } label: { row(rival) }.buttonStyle(.plain).accessibilityIdentifier("rival-\(rival.person.username)")
                    }
                    if home.more > 0 { Text("And \(home.more) more").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).padding(.horizontal, 16).padding(.top, 4) }
                }
            }
            .padding(.bottom, home.rivals.isEmpty ? 0 : 10)
        }
    }

    private func row(_ rival: Rival) -> some View {
        HStack(spacing: 13) {
            FaceView(person: rival.person, size: 46)
            VStack(alignment: .leading, spacing: 2) {
                Text(rival.person.username).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                Text(rival.score.verdict).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            Spacer(minLength: 4)
            if rival.score.started {
                (Text("\(rival.score.mine)").foregroundStyle(Theme.lime) + Text(" – ").foregroundStyle(Theme.quiet) + Text("\(rival.score.theirs)").foregroundStyle(Theme.rivalText))
                    .font(.spot(23, .black, relativeTo: .title3)).fixedSize()
            }
        }
        .padding(.horizontal, 16).padding(.vertical, 9).contentShape(.rect)
        .accessibilityElement(children: .combine)
    }
}
