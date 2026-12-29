import SwiftUI

/// A meal idea on its photo. Tap it to see what's in it, or the plus to log it straight away.
struct IdeaCard<Page: View>: View {
    var idea: MealIdea
    var add: () -> Void
    @ViewBuilder var open: () -> Page

    var body: some View {
        NavigationLink(destination: open) {
            GeometryReader { space in
                Picture(path: idea.card, size: 260) { Theme.card }
                    .frame(width: space.size.width, height: space.size.height).clipped()
                    .overlay {
                        LinearGradient(
                            stops: [.init(color: .clear, location: 0.38), .init(color: Theme.background.opacity(0.92), location: 0.86)], startPoint: .top, endPoint: .bottom)
                    }
                    .overlay(alignment: .bottomLeading) {
                        VStack(alignment: .leading, spacing: 5) {
                            Text(idea.name).font(.spot(17, .black)).foregroundStyle(Theme.text).multilineTextAlignment(.leading).lineLimit(3)
                            Text("\(idea.kcal.whole) kcal · \(idea.protein.whole) g protein").font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(Theme.text.opacity(0.85))
                                .lineLimit(1).minimumScaleFactor(0.8)
                        }
                        .padding(13)
                    }
            }
            .clipShape(.rect(cornerRadius: 22)).contentShape(.rect)
        }
        .buttonStyle(.plain)
        .overlay(alignment: .topTrailing) {
            Button(action: add) {
                Image(systemName: "plus").font(.system(size: 18, weight: .bold)).foregroundStyle(Theme.onLime)
                    .frame(width: 44, height: 44).background(Theme.lime, in: .circle)
            }
            .buttonStyle(.plain).padding(9).accessibilityLabel("Log \(idea.name)")
        }
    }
}

/// Every idea, narrowed down by meal and by what you're after.
struct MealIdeasView: View {
    @Environment(Gym.self) private var gym
    @State var ideas: MealIdeas?
    var day: String
    @State var meal: String?
    var added: (FoodAdded) -> Void
    @State private var want: String?
    @State private var problem: String?

    init(ideas: MealIdeas?, day: String, meal: String?, added: @escaping (FoodAdded) -> Void) {
        _ideas = State(initialValue: ideas)
        self.day = day
        _meal = State(initialValue: meal)
        self.added = added
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                if let ideas {
                    chips {
                        Chip(name: "All", on: meal == nil) { meal = nil }
                        ForEach(MealName.all, id: \.0) { key, name in Chip(name: name, on: meal == key) { meal = key } }
                    }
                    chips {
                        ForEach(ideas.wants) { each in Chip(name: each.name, on: want == each.key) { want = want == each.key ? nil : each.key } }
                    }
                    let found = ideas.ideas.filter(fits)
                    if found.isEmpty {
                        Text("No ideas like that yet. Try another filter.").font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 20)
                    }
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 150), spacing: 10)], spacing: 10) {
                        ForEach(found) { idea in
                            IdeaCard(idea: idea) { log(idea) } open: { IdeaView(idea: idea, ideas: ideas, day: day, meal: meal ?? idea.meal, added: added) }.frame(height: 214)
                        }
                    }
                    FoodCredit()
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle("Meal ideas").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func fits(_ idea: MealIdea) -> Bool {
        if let meal, idea.meal != meal { return false }
        if let want, !idea.wants.contains(want) { return false }
        return true
    }

    private func chips(@ViewBuilder _ content: () -> some View) -> some View {
        ScrollView(.horizontal) { HStack(spacing: 8, content: content) }.scrollIndicators(.hidden).scrollClipDisabled()
    }

    private func load() async {
        guard ideas == nil else { return }
        problem = nil
        do { ideas = try await gym.api.mealIdeas() } catch { problem = error.localizedDescription }
    }

    private func log(_ idea: MealIdea) {
        Task {
            do { added(try await gym.api.add(idea: idea.slug, id: UUID().uuidString, day: day, meal: meal ?? idea.meal)) } catch { gym.meet(error) }
        }
    }
}

/// One idea: its photo, its numbers and the foods in it.
struct IdeaView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var idea: MealIdea
    var ideas: MealIdeas?
    var day: String
    @State private var meal: String
    var added: (FoodAdded) -> Void
    @State private var id = UUID().uuidString
    @State private var sending = false

    init(idea: MealIdea, ideas: MealIdeas?, day: String, meal: String, added: @escaping (FoodAdded) -> Void) {
        self.idea = idea
        self.ideas = ideas
        self.day = day
        _meal = State(initialValue: meal)
        self.added = added
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                hero
                Text(idea.about).font(.spot(18)).foregroundStyle(Theme.text)
                HStack(spacing: 8) {
                    number("Calories", idea.kcal.whole, Theme.lime)
                    number("Protein", "\(idea.protein.whole) g", Theme.protein)
                    number("Carbs", "\(idea.carbs.whole) g", Theme.carbs)
                    number("Fat", "\(idea.fat.whole) g", Theme.fat)
                }
                SectionTitle(words: "What's in it").padding(.top, 8)
                ForEach(idea.items, id: \.self) { item in
                    NavigationLink { FoodItemView(food: item.food, dish: item.dish, name: item.name, day: day, meal: meal, added: added) } label: { row(item) }.buttonStyle(.plain)
                }
                Text("Eating a different amount? Tap a food to log it on its own, with your portion.").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                let alike = (ideas?.ideas ?? []).filter { $0.meal == idea.meal && $0.slug != idea.slug }
                if !alike.isEmpty {
                    SectionTitle(words: "More like this").padding(.top, 8)
                    ScrollView(.horizontal) {
                        LazyHStack(spacing: 10) {
                            ForEach(alike) { other in
                                IdeaCard(idea: other) { log(other, UUID().uuidString, leaves: false) } open: { IdeaView(idea: other, ideas: ideas, day: day, meal: meal, added: added) }
                                    .frame(width: 176, height: 220)
                            }
                        }
                    }
                    .scrollIndicators(.hidden).scrollClipDisabled()
                }
                if let credit = idea.credit { Text(credit).font(.spot(13, relativeTo: .footnote)).foregroundStyle(Theme.quiet) }
            }
            .padding(16).column()
        }
        .screen()
        .safeAreaInset(edge: .bottom) {
            HStack(spacing: 10) {
                Picker("Meal", selection: $meal) { ForEach(MealName.all, id: \.0) { Text($0.1).tag($0.0) } }
                    .tint(Theme.text).labelsHidden().frame(minWidth: 118, minHeight: 54).background(Theme.raised, in: .rect(cornerRadius: 17))
                Button("Log this meal") { log(idea, id, leaves: true) }.buttonStyle(BigButton()).disabled(sending).accessibilityIdentifier("log-meal")
            }
            .padding(.horizontal, 16).padding(.vertical, 10).column()
        }
        .navigationTitle(idea.name).navigationBarTitleDisplayMode(.inline)
    }

    private var hero: some View {
        Picture(path: idea.photo, size: 420) { Theme.card }
            .frame(maxWidth: .infinity).frame(height: 300).clipped()
            .overlay { LinearGradient(stops: [.init(color: .clear, location: 0.4), .init(color: Theme.background.opacity(0.92), location: 0.95)], startPoint: .top, endPoint: .bottom) }
            .overlay(alignment: .bottomLeading) {
                VStack(alignment: .leading, spacing: 9) {
                    HStack(spacing: 6) {
                        ForEach((ideas?.wants ?? []).filter { idea.wants.contains($0.key) }) { want in
                            Text(want.name).font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(Theme.onLime)
                                .padding(.horizontal, 11).padding(.vertical, 6).background(Theme.lime, in: .capsule)
                        }
                    }
                    Text(idea.name).font(.spot(31, .black, relativeTo: .title)).tracking(-0.8).foregroundStyle(Theme.text)
                }
                .padding(18)
            }
            .clipShape(.rect(cornerRadius: 28))
    }

    private func number(_ name: String, _ value: String, _ colour: Color) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Capsule().fill(colour).frame(width: 20, height: 4)
            Text(value).font(.spot(18, .black)).foregroundStyle(Theme.text).lineLimit(1).minimumScaleFactor(0.7)
            Text(name).font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet).lineLimit(1).minimumScaleFactor(0.8)
        }
        .padding(11).frame(maxWidth: .infinity, alignment: .leading).background(Theme.card, in: .rect(cornerRadius: 16))
        .accessibilityElement(children: .combine)
    }

    private func row(_ item: MealIdea.Item) -> some View {
        HStack(spacing: 13) {
            FoodPicture(path: item.picture)
            VStack(alignment: .leading, spacing: 2) {
                Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                Text(item.portion).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            .multilineTextAlignment(.leading)
            Spacer(minLength: 4)
            Kcal(item.kcal)
            Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
        }
        .padding(11).background(Theme.card, in: .rect(cornerRadius: 20)).contentShape(.rect)
    }

    private func log(_ idea: MealIdea, _ id: String, leaves: Bool) {
        sending = true
        Task {
            defer { sending = false }
            do {
                added(try await gym.api.add(idea: idea.slug, id: id, day: day, meal: meal))
                self.id = UUID().uuidString
                if leaves { dismiss() }
            } catch {
                gym.meet(error)
            }
        }
    }
}
