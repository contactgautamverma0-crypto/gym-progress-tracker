import SwiftUI

extension Theme {
    /// The other person, next to your lime.
    static let rival = Color(0x4D9FFF)
    static let rivalText = Color(0x8CC2FF)
}

/// Friends, stories and posts: what more than one screen shows.
@MainActor @Observable
final class Social {
    /// A record you set today, and haven't shared or turned down.
    struct Offer: Codable, Hashable, Identifiable {
        var lift: Int
        var name: String
        var words: String
        var day: String
        var id: Int { lift }
    }

    private(set) var home: FeedHome?
    private(set) var offers: [Offer] = []
    /// The newest version of posts that have changed since they were loaded.
    private var latest: [Int: Post] = [:]
    private var deleted: Set<Int> = []
    @ObservationIgnored private let gym: Gym

    init(gym: Gym) {
        self.gym = gym
        home = Shelf.read("feed-home")
        offers = Shelf.read("offers") ?? []
    }

    var api: API { gym.api }
    var on: Bool { home?.state == "on" }

    func refresh() async {
        guard gym.signedIn, let fresh = try? await api.feedHome() else { return }
        take(fresh.posts + fresh.stories.flatMap(\.items).map(\.post))
        home = fresh
        Shelf.write("feed-home", fresh)
    }

    func forget() {
        home = nil
        offers = []
        latest = [:]
        deleted = []
    }

    // MARK: Posts

    /// Fresh from the website, so anything remembered about them is out of date.
    func take(_ posts: [Post]) { for post in posts { latest[post.id] = nil } }
    func now(_ post: Post) -> Post { latest[post.id] ?? post }
    func gone(_ post: Post) -> Bool { deleted.contains(post.id) }
    func update(_ post: Post) { latest[post.id] = post }

    /// Shows it straight away, then puts right whatever the website says.
    func react(_ kind: Reaction, to post: Post) async {
        let before = now(post)
        var after = before
        if let mine = before.mine { after.counts[mine] = max(0, (before.counts[mine] ?? 1) - 1) }
        after.mine = before.mine == kind.rawValue ? nil : kind.rawValue
        if let mine = after.mine { after.counts[mine, default: 0] += 1 }
        latest[post.id] = after
        do {
            let answer = try await api.react(kind, to: post.id)
            after.mine = answer.mine
            after.counts = answer.counts
            latest[post.id] = after
        } catch {
            latest[post.id] = before
            gym.meet(error)
        }
    }

    func delete(_ post: Post) async {
        do {
            try await api.delete(post: post.id)
            deleted.insert(post.id)
            gym.say(post.story ? "Story deleted" : "Post deleted")
            await refresh()
        } catch {
            gym.meet(error)
        }
    }

    /// Nothing from them shows any more, straight away.
    func block(_ person: Person) async -> Bool {
        do {
            _ = try await api.block(person.username)
            gym.say("Blocked \(person.username). Neither of you can see the other any more.")
            await refresh()
            return true
        } catch {
            gym.meet(error)
            return false
        }
    }

    // MARK: Records to share

    func got(_ answer: SetAnswer, _ item: SetToSend) {
        guard let lift = answer.lift, item.day == Day.text(), let home, ["on", "ask"].contains(home.state), !home.friends.isEmpty else { return }
        offers.removeAll { $0.lift == lift || $0.day != Day.text() }
        offers.append(Offer(lift: lift, name: answer.exercise, words: setText(item.weight, item.reps), day: item.day))
        Shelf.write("offers", offers)
    }

    var todaysOffers: [Offer] { offers.filter { $0.day == Day.text() } }

    func skipOffers() {
        offers = []
        Shelf.write("offers", offers)
    }

    func shareOffers() async {
        let lifts = todaysOffers.map(\.lift)
        do {
            try await api.share(records: lifts)
            skipOffers()
            gym.say("Shared with your friends")
            await refresh()
        } catch {
            if case Problem.said = error { skipOffers() }
            gym.meet(error)
        }
    }
}
