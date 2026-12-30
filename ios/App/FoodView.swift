import SwiftUI

/// What you've eaten in a day, against what you're aiming for.
struct FoodView: View {
    @Environment(Gym.self) private var gym
    @Environment(Route.self) private var route
    @Environment(\.scenePhase) private var phase
    /// Nil is today, so the page moves on by itself at midnight.
    @State private var day: String?
    @State private var food: FoodDay? = Shelf.read("food")
    @State private var ideas: MealIdeas? = Shelf.read("ideas")
    @State private var problem: String?
    @State private var adding: Adding?
    @State private var targeting = false
    @State private var scanning = false

    struct Adding: Identifiable {
        var meal: String
        var id: String { meal }
    }

    private var shown: String { day ?? Day.text() }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    WeekStrip(week: food?.week ?? [], shown: shown) { pick($0) }.padding(.top, 6)
                    if let food, food.day == shown {
                        PlateCard(food: food) { targeting = true }
                        HStack(spacing: 10) {
                            Button { adding = Adding(meal: MealName.now()) } label: {
                                Label("Search foods", systemImage: "magnifyingglass")
                                    .font(.spot(17)).foregroundStyle(Theme.quiet)
                                    .frame(maxWidth: .infinity, minHeight: 54, alignment: .leading).padding(.horizontal, 18)
                                    .background(Theme.card, in: .rect(cornerRadius: 17)).contentShape(.rect)
                            }
                            .accessibilityIdentifier("search-foods")
                            Button { scanning = true } label: {
                                Label("Scan", systemImage: "camera.viewfinder").font(.spot(17, .bold)).foregroundStyle(Theme.onLime)
                                    .padding(.horizontal, 18).frame(minHeight: 54).background(Theme.lime, in: .rect(cornerRadius: 17)).contentShape(.rect)
                            }
                            .accessibilityLabel("Scan your food").accessibilityIdentifier("scan-food")
                        }
                        .buttonStyle(.plain)
                        ForEach(food.meals) { meal in section(meal) }
                        NutrientTable(nutrients: food.nutrients, empty: food.empty, missing: food.missing).padding(.top, 14)
                        targetsRow(food).padding(.top, 8)
                        FoodCredit()
                    } else {
                        Waiting(problem: problem) { await load() }
                    }
                }
                .padding(.horizontal, 16).padding(.bottom, 24).column()
            }
            .refreshable { await load() }
            .screen()
            .navigationTitle(day.map { Day.words($0) } ?? "Food")
            .sheet(item: $adding) { FoodSearchView(meal: $0.meal, day: shown, added: added) }
            .fullScreenCover(isPresented: $scanning) {
                ScannerView(day: shown, meal: MealName.now(), added: added) { which, photo in route.open(PhotoStart(kind: .meal, which: which, photo: photo)) }
            }
            .sheet(isPresented: $targeting) {
                if let food { TargetsView(food: food) { Task { await load() } } }
            }
            .task { await load(); await loadIdeas() }
            .onChange(of: phase) { _, now in if now == .active { Task { await load() } } }
        }
    }

    // MARK: Meals

    @ViewBuilder private func section(_ meal: FoodDay.Meal) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 9) {
            Text(meal.name).font(.spot(22, .black, relativeTo: .title3)).foregroundStyle(Theme.text).accessibilityAddTraits(.isHeader)
            if !meal.entries.isEmpty { Text("\(meal.kcal.whole) kcal").font(.spot(16)).foregroundStyle(Theme.quiet) }
            Spacer(minLength: 4)
            if !meal.entries.isEmpty {
                Button { route.open(PhotoStart(kind: .meal, which: "\(shown):\(meal.key)")) } label: { IconLabel(icon: "camera") }
                    .buttonStyle(.plain).foregroundStyle(Theme.quiet).accessibilityLabel("Put \(meal.name.lowercased()) on a photo").accessibilityIdentifier("photo-\(meal.key)")
                    .alignmentGuide(.firstTextBaseline) { $0[VerticalAlignment.center] + 6 }
            }
            Button { adding = Adding(meal: meal.key) } label: { Label("Add", systemImage: "plus") }
                .buttonStyle(ChipStyle(resting: Theme.raised))
                .accessibilityLabel("Add to \(meal.name.lowercased())").accessibilityIdentifier("add-\(meal.key)")
        }
        .padding(.top, 14)
        if meal.entries.isEmpty {
            if let ideas { ideasRow(ideas.ideas.filter { $0.meal == meal.key }, meal) }
        } else {
            VStack(spacing: 8) { ForEach(meal.entries) { entry($0, meal) } }
        }
    }

    private func entry(_ item: FoodDay.Entry, _ meal: FoodDay.Meal) -> some View {
        HStack(spacing: 0) {
            NavigationLink { FoodItemView(food: item.food, dish: item.dish, name: item.name, day: shown, meal: meal.key, added: added) } label: {
                HStack(spacing: 13) {
                    FoodPicture(path: item.picture)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                        Text(item.portion).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                        Text("P \(item.protein.whole) · C \(item.carbs.whole) · F \(item.fat.whole)").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                            .accessibilityLabel("\(item.protein.whole) g protein, \(item.carbs.whole) g carbs, \(item.fat.whole) g fat")
                    }
                    .multilineTextAlignment(.leading)
                    Spacer(minLength: 4)
                    Kcal(item.kcal)
                }
                .contentShape(.rect)
            }
            .buttonStyle(.plain)
            Button { remove(item) } label: { IconLabel(icon: "trash") }
                .buttonStyle(.plain).foregroundStyle(Theme.quiet).accessibilityLabel("Remove \(item.name)")
        }
        .padding(.leading, 11).padding(.vertical, 10)
        .background(Theme.card, in: .rect(cornerRadius: 20))
    }

    private func ideasRow(_ found: [MealIdea], _ meal: FoodDay.Meal) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("\(meal.key == "snacks" ? "Snack" : meal.name) ideas, one tap to log").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            ScrollView(.horizontal) {
                LazyHStack(spacing: 10) {
                    ForEach(found) { idea in
                        IdeaCard(idea: idea) { log(idea, meal.key) } open: { IdeaView(idea: idea, ideas: ideas, day: shown, meal: meal.key, added: added) }
                            .frame(width: 176, height: 220)
                    }
                    NavigationLink { MealIdeasView(ideas: ideas, day: shown, meal: meal.key, added: added) } label: {
                        VStack(spacing: 8) {
                            Image(systemName: "fork.knife").font(.system(size: 22, weight: .bold)).foregroundStyle(Theme.lime)
                            Text("All meal ideas").font(.spot(16, .bold)).foregroundStyle(Theme.text)
                        }
                        .frame(width: 140, height: 220).background(Theme.card, in: .rect(cornerRadius: 22))
                    }
                    .buttonStyle(.plain)
                }
            }
            .scrollIndicators(.hidden).scrollClipDisabled()
        }
    }

    private func targetsRow(_ food: FoodDay) -> some View {
        Button { targeting = true } label: {
            RowLabel(name: "Daily targets", icon: "target", detail: food.targets.kcal.map { "\(Double($0).whole) kcal" } ?? "Not set")
        }
        .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20))
        .accessibilityIdentifier("targets")
    }

    // MARK: Changes

    private func pick(_ picked: String) {
        day = picked == Day.text() ? nil : picked
        Task { await load() }
    }

    private func load() async {
        problem = nil
        let asked = shown
        do {
            let fresh = try await gym.api.food(asked)
            guard asked == shown else { return }  // another day was picked while this one loaded
            food = fresh
            if asked == Day.text() {
                Shelf.write("food", fresh)
                gym.show(food: .init(eaten: fresh.totals, targets: fresh.targets))
            }
        } catch {
            problem = error.localizedDescription
            if food?.day == shown { gym.meet(error) }
        }
    }

    private func loadIdeas() async {
        guard let fresh = try? await gym.api.mealIdeas() else { return }
        ideas = fresh
        Shelf.write("ideas", fresh)
    }

    private func added(_ answer: FoodAdded) {
        gym.say(answer.words)
        Task { await load() }
    }

    private func log(_ idea: MealIdea, _ meal: String) {
        Task {
            do { added(try await gym.api.add(idea: idea.slug, id: UUID().uuidString, day: shown, meal: meal)) } catch { gym.meet(error) }
        }
    }

    private func remove(_ item: FoodDay.Entry) {
        if let meal = food?.meals.firstIndex(where: { $0.entries.contains(item) }) {
            withAnimation(.snappy) { food?.meals[meal].entries.removeAll { $0.id == item.id } }
        }
        Task {
            do { try await gym.api.delete(food: item.id) } catch { gym.meet(error) }
            await load()
        }
    }
}

// MARK: Pieces

/// Monday to Sunday, each with a ring that fills up as you eat.
struct WeekStrip: View {
    var week: [FoodDay.Weekday]
    var shown: String
    var pick: (String) -> Void

    var body: some View {
        let today = Day.text(), monday = Day.add(-Day.weekday(Day.date(shown)), to: shown)
        HStack(spacing: 0) {
            Button { pick(Day.add(-7, to: shown)) } label: { Image(systemName: "chevron.left").font(.system(size: 15, weight: .bold)).frame(width: 26, height: 60).contentShape(.rect) }
                .accessibilityLabel("The week before")
            ForEach(0..<7, id: \.self) { at in
                let day = Day.add(at, to: monday), found = week.first { $0.day == day }, picked = day == shown
                Button { pick(day) } label: {
                    VStack(spacing: 7) {
                        Text(Day.name(at).prefix(1)).font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(picked ? Theme.text : Theme.quiet)
                        Text(String(Int(day.suffix(2)) ?? 0))
                            .font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(picked ? Theme.onLime : Theme.text)
                            .minimumScaleFactor(0.7).lineLimit(1)
                            .frame(width: 32, height: 32).background(picked ? Theme.text : .clear, in: .circle)
                            .padding(4)
                            .overlay {
                                Circle().stroke(Theme.raised, lineWidth: 3)
                                Circle().trim(from: 0, to: found?.done ?? 0)
                                    .stroke(found?.over == true ? Color(0xFF5A4F) : Theme.lime, style: StrokeStyle(lineWidth: 3, lineCap: .round))
                                    .rotationEffect(.degrees(-90))
                            }
                    }
                    .frame(maxWidth: .infinity).contentShape(.rect)
                }
                .disabled(day > today).opacity(day > today ? 0.35 : 1)
                .accessibilityLabel("\(Day.name(at)) \(Int(day.suffix(2)) ?? 0): \((found?.kcal ?? 0).whole) kcal")
                .accessibilityAddTraits(picked ? .isSelected : [])
            }
            let next = Day.add(7, to: monday)
            Button { pick(min(Day.add(7, to: shown), today)) } label: { Image(systemName: "chevron.right").font(.system(size: 15, weight: .bold)).frame(width: 26, height: 60).contentShape(.rect) }
                .disabled(next > today).opacity(next > today ? 0.3 : 1)
                .accessibilityLabel("The week after")
        }
        .buttonStyle(.plain).foregroundStyle(Theme.quiet)
    }
}

/// Calories so far, in a ring that fills up to your target.
struct KcalRing: View {
    var eaten: Double
    var target: Int?
    var size: CGFloat = 104
    /// Shows what's left instead of what's eaten.
    var left = false
    var hole = Theme.background

    var body: some View {
        let goal = Double(target ?? 0), over = target != nil && eaten > goal
        let number = left && target != nil ? abs(goal - eaten) : eaten
        let words = target.map { left ? (over ? "kcal over" : "kcal left") : "of \(Double($0).whole)" } ?? "kcal"
        ZStack {
            Circle().fill(hole)
            Circle().stroke(.white.opacity(0.16), lineWidth: size * 0.09)
            Circle().trim(from: 0, to: over ? 1 : goal > 0 ? min(eaten / goal, 1) : 0)
                .stroke(over ? Color(0xFF5A4F) : Theme.lime, style: StrokeStyle(lineWidth: size * 0.09, lineCap: .round)).rotationEffect(.degrees(-90))
            VStack(spacing: 1) {
                Text(number.whole).font(.spot(size * 0.23, .black)).foregroundStyle(Theme.text).contentTransition(.numericText())
                Text(words).font(.spot(size * 0.125)).foregroundStyle(Theme.quiet)
            }
            .minimumScaleFactor(0.6).lineLimit(1).padding(size * 0.1)
        }
        .padding(size * 0.045)
        .frame(width: size, height: size)
        .accessibilityElement(children: .combine)
    }
}

/// Protein, carbs or fat, with a bar towards the target.
struct MacroBox: View {
    var name: String
    var value: Double
    var target: Int?
    var colour: Color
    var fill = Theme.card.opacity(0.9)

    var body: some View {
        VStack(alignment: .leading, spacing: 5) {
            Text(name).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            HStack(alignment: .firstTextBaseline, spacing: 2) {
                Text(value.whole).font(.spot(20, .black, relativeTo: .title3)).foregroundStyle(Theme.text)
                Text(target.map { "/ \($0) g" } ?? "g").font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet)
            }
            .minimumScaleFactor(0.6).lineLimit(1)
            Meter(share: target.map { $0 > 0 ? value / Double($0) : 0 } ?? 0, colour: colour, track: .white.opacity(0.16), height: 5)
        }
        .padding(.horizontal, 12).padding(.vertical, 11).frame(maxWidth: .infinity, alignment: .leading)
        .background(fill, in: .rect(cornerRadius: 16))
        .accessibilityElement(children: .combine)
    }
}

struct PlateCard: View {
    var food: FoodDay
    var target: () -> Void

    var body: some View {
        let eaten = food.totals.kcal, goal = food.targets.kcal
        VStack(spacing: 16) {
            Spacer(minLength: 120)
            HStack(spacing: 18) {
                KcalRing(eaten: eaten, target: goal)
                VStack(alignment: .leading, spacing: 2) {
                    if let goal {
                        Text(abs(Double(goal) - eaten).whole).font(.spot(38, .black, relativeTo: .largeTitle)).tracking(-1).foregroundStyle(Theme.text)
                        Text(eaten <= Double(goal) ? "kcal left" : "kcal over").font(.spot(17)).foregroundStyle(Theme.text.opacity(0.85))
                    } else {
                        if food.empty {
                            Text("What's on your plate?").font(.spot(24, .black, relativeTo: .title2)).foregroundStyle(Theme.text)
                        } else {
                            Text(eaten.whole).font(.spot(38, .black, relativeTo: .largeTitle)).tracking(-1).foregroundStyle(Theme.text)
                            Text("kcal so far").font(.spot(17)).foregroundStyle(Theme.text.opacity(0.85))
                        }
                        Button(action: target) { Text("Set a calorie target").font(.spot(16, .bold)).frame(minHeight: 36).contentShape(.rect) }
                            .buttonStyle(.plain).foregroundStyle(Theme.lime)
                    }
                }
                Spacer(minLength: 0)
            }
            HStack(spacing: 8) {
                MacroBox(name: "Protein", value: food.totals.protein, target: food.targets.protein, colour: Theme.protein)
                MacroBox(name: "Carbs", value: food.totals.carbs, target: food.targets.carbs, colour: Theme.carbs)
                MacroBox(name: "Fat", value: food.totals.fat, target: food.targets.fat, colour: Theme.fat)
            }
        }
        .padding(16)
        .background {
            GeometryReader { space in
                Picture(path: food.cover, size: 420) { Theme.card }
                    .frame(width: space.size.width, height: space.size.height).clipped()
                    .overlay {
                        LinearGradient(
                            stops: [
                                .init(color: Theme.background.opacity(0.1), location: 0.12), .init(color: Theme.background.opacity(0.8), location: 0.56),
                                .init(color: Theme.background.opacity(0.96), location: 0.9),
                            ],
                            startPoint: .top, endPoint: .bottom)
                    }
            }
        }
        .clipShape(.rect(cornerRadius: 28))
    }
}

/// A food's photo, or its drawing on a dark tile when there's no free photo of it.
struct FoodPicture: View {
    var path: String
    var size: CGFloat = 60

    var body: some View {
        let drawn = path.contains("/foods/i/") || path.contains("/foods/e/")
        Picture(path: path, size: size, fit: drawn) { Color.clear }
            .padding(drawn ? size * 0.1 : 0)
            .frame(width: size, height: size)
            .background(Theme.raised.opacity(drawn ? 0.7 : 1))
            .clipShape(.rect(cornerRadius: size * 0.24))
            .accessibilityHidden(true)
    }
}

struct Kcal: View {
    var amount: Double
    init(_ amount: Double) { self.amount = amount }

    var body: some View {
        (Text(amount.whole).font(.spot(17, .black)).foregroundStyle(Theme.text) + Text(" kcal").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet))
            .fixedSize()
    }
}

/// The macros and fats, each with how much of a day's worth it is.
struct NutrientTable: View {
    var title = "Macros and fats"
    var nutrients: [Nutrient]
    var empty = false
    var missing = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            SectionTitle(words: title)
            if empty {
                Text("Log something to see your protein, carbs, fibre and fats for the day.").font(.spot(16)).foregroundStyle(Theme.quiet)
            } else {
                Text("Percentages are of the US FDA daily values for adults." + (missing ? " Some foods don't list every nutrient, so a few totals may be a little low." : ""))
                    .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                group("Macros", "macro")
                group("Fats", "fat")
            }
        }
    }

    private func group(_ name: String, _ key: String) -> some View {
        Card(padding: 0) {
            VStack(spacing: 0) {
                Text(name).font(.spot(15, .black, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).accessibilityAddTraits(.isHeader)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(.horizontal, 16).padding(.top, 13).padding(.bottom, 5)
                ForEach(nutrients.filter { $0.group == key }) { row($0) }
            }
            .padding(.bottom, 8)
        }
        .padding(.top, 4)
    }

    private func row(_ item: Nutrient) -> some View {
        HStack(spacing: 10) {
            Text(item.name).font(.spot(16)).foregroundStyle(item.amount == nil ? Theme.quiet : Theme.text)
            Spacer(minLength: 4)
            Text("\(item.words) \(item.unit)").font(.spot(16, .bold)).foregroundStyle(Theme.text).monospacedDigit()
            let share = item.daily.map { (item.amount ?? 0) / $0 }
            Meter(share: share ?? 0, colour: Theme.flame).frame(width: 46).opacity(share == nil ? 0 : 1)
            Text(share.map { item.amount == nil ? "–" : "\(Int(($0 * 100).rounded()))%" } ?? "").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).monospacedDigit()
                .frame(width: 44, alignment: .trailing)
        }
        .padding(.horizontal, 16).frame(minHeight: 40)
        .accessibilityElement(children: .combine)
    }
}

struct FoodCredit: View {
    @Environment(Gym.self) private var gym

    var body: some View {
        let words = "Nutrition data from [USDA FoodData Central](https://fdc.nal.usda.gov) (public domain). [Food photo credits](\(gym.server.absoluteString)/credits)"
        Text(LocalizedStringKey(words))
            .font(.spot(13, relativeTo: .footnote)).foregroundStyle(Theme.quiet).padding(.top, 10)
    }
}
