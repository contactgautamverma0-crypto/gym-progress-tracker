import SwiftUI

/// Find a food, then say how much of it you had.
struct FoodSearchView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var meal: String
    var day: String
    var added: (FoodAdded) -> Void
    @State private var search: String
    @State private var hits: [FoodHit] = Shelf.read("everyday-foods") ?? []
    @State private var searched = ""
    @State private var problem: String?

    /// `words` is something to start with, if you came here for one food.
    init(meal: String, day: String, words: String = "", added: @escaping (FoodAdded) -> Void) {
        self.meal = meal
        self.day = day
        self.added = added
        _search = State(initialValue: words)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 8) {
                    if hits.isEmpty, let problem {
                        Waiting(problem: problem) { await find() }
                    } else if hits.isEmpty, searched.isEmpty {
                        Waiting { await find() }
                    } else if hits.isEmpty {
                        Text("No foods match \"\(searched)\". Try fewer or simpler words, like \"chicken\" instead of \"chicken tenders with sauce\".")
                            .font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 20)
                    } else {
                        SectionTitle(words: searched.isEmpty ? "Everyday foods" : hits.count == 1 ? "1 match" : "\(hits.count) matches").padding(.bottom, 4)
                        ForEach(hits) { hit in
                            NavigationLink {
                                FoodItemView(food: hit.food, dish: hit.dish, name: hit.name, day: day, meal: meal) { answer in
                                    added(answer)
                                    dismiss()
                                }
                            } label: { row(hit) }
                                .buttonStyle(.plain).accessibilityIdentifier("food-\(hit.name)")
                        }
                        FoodCredit()
                    }
                }
                .padding(16).column()
            }
            .scrollDismissesKeyboard(.immediately)
            .screen()
            .searchable(text: $search, placement: .navigationBarDrawer(displayMode: .always), prompt: "Search foods, like chicken breast")
            .autocorrectionDisabled()
            .navigationTitle("Add to \((MealName.all.first { $0.0 == meal }?.1 ?? "food").lowercased())")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
            .task(id: search) {
                // Waits for a gap in the typing, so it isn't asking after every letter.
                if !search.isEmpty { try? await Task.sleep(for: .milliseconds(250)) }
                if !Task.isCancelled { await find() }
            }
        }
        .presentationBackground(Theme.background)
    }

    private func row(_ hit: FoodHit) -> some View {
        HStack(spacing: 13) {
            FoodPicture(path: hit.picture)
            VStack(alignment: .leading, spacing: 2) {
                Text(hit.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                Text(hit.portion).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            .multilineTextAlignment(.leading)
            Spacer(minLength: 4)
            if let kcal = hit.kcal { Kcal(kcal) }
            Image(systemName: "chevron.right").font(.system(size: 13, weight: .bold)).foregroundStyle(Theme.quiet)
        }
        .padding(11).background(Theme.card, in: .rect(cornerRadius: 20)).contentShape(.rect)
    }

    private func find() async {
        let asked = search.trimmingCharacters(in: .whitespaces)
        problem = nil
        do {
            let found = try await gym.api.foods(matching: asked)
            guard !Task.isCancelled else { return }
            hits = found
            searched = asked
            if asked.isEmpty { Shelf.write("everyday-foods", found) }
        } catch is CancellationError {
            return
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// One food: how much you had, and what's in that much.
struct FoodItemView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var food: String
    var dish: String?
    var name: String
    var day: String
    @State var meal: String
    var scanned = false
    var added: (FoodAdded) -> Void

    @State private var item: FoodItem?
    /// Which portion, or -1 to type the grams.
    @State private var portion = 0
    @State private var count: Double? = 1
    @State private var grams: Double? = 100
    @State private var id = UUID().uuidString
    @State private var sending = false
    @State private var problem: String?

    init(food: String, dish: String?, name: String, day: String, meal: String, scanned: Bool = false, added: @escaping (FoodAdded) -> Void) {
        self.food = food
        self.dish = dish
        self.name = name
        self.day = day
        _meal = State(initialValue: meal)
        self.scanned = scanned
        self.added = added
    }

    private var amount: Double {
        guard let item else { return 0 }
        return portion < 0 ? grams ?? 0 : item.portions[portion].grams * (count ?? 0)
    }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let item {
                    HStack(spacing: 16) {
                        FoodPicture(path: item.picture, size: 104)
                        VStack(alignment: .leading, spacing: 4) {
                            Text(item.name).font(.spot(27, .black, relativeTo: .title)).tracking(-0.6).foregroundStyle(Theme.text)
                            if let credit = item.credit { Text(credit).font(.spot(13, relativeTo: .caption)).foregroundStyle(Theme.quiet) }
                        }
                        Spacer(minLength: 0)
                    }
                    if item.recipe {
                        note("Worked out from a typical recipe, so yours will differ a bit.")
                    } else if item.usdaName != item.name {
                        note("USDA: \(item.usdaName)")
                    }
                    if !item.note.isEmpty { Label(item.note, systemImage: "lightbulb.fill").font(.spot(15)).foregroundStyle(Theme.quiet) }
                    amounts(item)
                    summary(item)
                    if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                    Button(action: add) { if sending { ProgressView().tint(Theme.onLime) } else { Text("Add to \((MealName.all.first { $0.0 == meal }?.1 ?? "food log").lowercased())") } }
                        .buttonStyle(BigButton()).disabled(sending || amount <= 0).accessibilityIdentifier("add-food")
                    NutrientTable(title: "Full breakdown", nutrients: item.nutrients.map { $0.times(amount / 100) }).padding(.top, 10)
                    Text("For the amount above. A dash means USDA has no value for it.").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .scrollDismissesKeyboard(.interactively)
        .screen()
        .navigationTitle(name)
        .navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func note(_ words: String) -> some View { Text(words).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet) }

    private func amounts(_ item: FoodItem) -> some View {
        Card {
            VStack(spacing: 14) {
                HStack {
                    Text("Portion").font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    Spacer(minLength: 10)
                    Picker("Portion", selection: $portion) {
                        ForEach(item.portions.indices, id: \.self) { Text(item.portions[$0].text).tag($0) }
                        Text("Enter grams").tag(-1)
                    }
                    .tint(Theme.lime).labelsHidden().accessibilityIdentifier("portion")
                }
                Divider().overlay(Theme.line.opacity(0.5))
                if portion < 0 {
                    NumberDial(label: "Grams", unit: "g", least: 1, most: 5000, step: 10, start: 100, whole: false, value: $grams)
                } else {
                    // Halves for a cup of something, whole ones once it's six dumplings.
                    NumberDial(label: "How many", unit: "", least: 0.25, most: 50, step: (count ?? 1) >= 3 ? 1 : 0.5, start: 1, whole: false, value: $count)
                }
                Divider().overlay(Theme.line.opacity(0.5))
                HStack {
                    Text("Meal").font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    Spacer(minLength: 10)
                    Picker("Meal", selection: $meal) { ForEach(MealName.all, id: \.0) { Text($0.1).tag($0.0) } }.tint(Theme.lime).labelsHidden()
                }
            }
        }
        .onChange(of: portion) { before, now in
            // The same amount, so changing how it's measured doesn't change what you had.
            if now < 0, before >= 0 { grams = (item.portions[before].grams * (count ?? 1)).rounded() }
        }
    }

    private func summary(_ item: FoodItem) -> some View {
        func eaten(_ key: String) -> Double { (item.nutrients.first { $0.key == key }?.amount ?? 0) * amount / 100 }
        return Card {
            VStack(alignment: .leading, spacing: 13) {
                HStack(alignment: .firstTextBaseline, spacing: 7) {
                    Text(eaten("kcal").whole).font(.spot(40, .black, relativeTo: .largeTitle)).tracking(-1).foregroundStyle(Theme.text).contentTransition(.numericText())
                    Text("kcal in \(((amount * 10).rounded() / 10).plain) g").font(.spot(16)).foregroundStyle(Theme.quiet)
                }
                .accessibilityElement(children: .combine).accessibilityIdentifier("kcal")
                HStack(spacing: 8) {
                    part("Protein", eaten("protein"), Theme.protein)
                    part("Carbs", eaten("carbs"), Theme.carbs)
                    part("Fat", eaten("fat"), Theme.fat)
                }
            }
        }
    }

    private func part(_ name: String, _ grams: Double, _ colour: Color) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Capsule().fill(colour).frame(width: 22, height: 4)
            Text("\(((grams * 10).rounded() / 10).plain) g").font(.spot(18, .black)).foregroundStyle(Theme.text).minimumScaleFactor(0.7).lineLimit(1)
            Text(name).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
        .padding(12).frame(maxWidth: .infinity, alignment: .leading).background(Theme.raised.opacity(0.6), in: .rect(cornerRadius: 15))
        .accessibilityElement(children: .combine)
    }

    private func load() async {
        guard item == nil else { return }
        problem = nil
        do {
            let found = try await gym.api.foodItem(food, dish: dish)
            portion = found.portions.indices.contains(found.portion) ? found.portion : -1
            count = found.count
            item = found
        } catch {
            problem = error.localizedDescription
        }
    }

    private func add() {
        sending = true
        problem = nil
        Task {
            defer { sending = false }
            let picked = portion >= 0
            let sent = FoodToAdd(
                id: id, food: food, dish: dish, scanned: scanned, day: day, meal: meal,
                portion: picked ? portion : nil, count: picked ? count : nil, grams: picked ? nil : grams)
            do {
                let answer = try await gym.api.add(sent)
                id = UUID().uuidString
                added(answer)
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// The calories and macros you're aiming for each day.
struct TargetsView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var food: FoodDay
    var saved: () -> Void
    @State private var values: [String: Double?]
    @State private var saving = false
    @State private var problem: String?

    init(food: FoodDay, saved: @escaping () -> Void) {
        self.food = food
        self.saved = saved
        let now = food.targets
        _values = State(initialValue: [
            "kcal": now.kcal.map { Double($0) }, "protein": now.protein.map { Double($0) },
            "carbs": now.carbs.map { Double($0) }, "fat": now.fat.map { Double($0) },
        ])
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if let plan = food.plan {
                        PlanCard(plan: plan)
                        if !plan.inUse { Button("Use this target") { save { try await gym.api.useSuggestedTargets() } }.buttonStyle(BigButton()).disabled(saving) }
                    } else {
                        Card {
                            VStack(alignment: .leading, spacing: 10) {
                                Label("Not sure what to aim for?", systemImage: "target").font(.spot(18, .black)).foregroundStyle(Theme.text)
                                Text("Tell us your goal, weight, height and age, and we'll work it out.").font(.spot(16)).foregroundStyle(Theme.quiet)
                                NavigationLink("Add your details") { DetailsView { _ in saved() } }.buttonStyle(BigButton(quiet: true))
                            }
                        }
                    }
                    SectionTitle(words: "Set your own").padding(.top, 10)
                    Text("Leave any empty to just track it." + (food.hint.map { " " + $0 } ?? "")).font(.spot(16)).foregroundStyle(Theme.quiet)
                    Card {
                        VStack(spacing: 14) {
                            dial("Calories", "kcal", "kcal", 10_000)
                            Divider().overlay(Theme.line.opacity(0.5))
                            dial("Protein", "g", "protein", 600)
                            Divider().overlay(Theme.line.opacity(0.5))
                            dial("Carbs", "g", "carbs", 1500)
                            Divider().overlay(Theme.line.opacity(0.5))
                            dial("Fat", "g", "fat", 600)
                        }
                    }
                    if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                    Button("Save targets") { save { try await gym.api.save(typed) } }.buttonStyle(BigButton(quiet: food.plan?.inUse == false)).disabled(saving)
                        .accessibilityIdentifier("save-targets")
                }
                .padding(16).column()
            }
            .scrollDismissesKeyboard(.interactively)
            .screen()
            .navigationTitle("Daily targets").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
        .presentationBackground(Theme.background)
    }

    private func dial(_ label: String, _ unit: String, _ key: String, _ most: Double) -> some View {
        NumberDial(label: label, unit: unit, least: 0, most: most, step: 0, start: 0, whole: true, value: Binding { values[key] ?? nil } set: { values[key] = $0 })
    }

    private var typed: Targets {
        func number(_ key: String) -> Int? { (values[key] ?? nil).map { Int($0) } }
        return Targets(kcal: number("kcal"), protein: number("protein"), carbs: number("carbs"), fat: number("fat"))
    }

    private func save(_ change: @escaping () async throws -> Void) {
        saving = true
        problem = nil
        Task {
            defer { saving = false }
            do {
                try await change()
                gym.say("Targets saved")
                saved()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// The target suggested for you, and how it's worked out.
struct PlanCard: View {
    var plan: FoodPlan
    @State private var explaining = false

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: 13) {
                Text("Suggested for you: \(plan.goal.lowercased())").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
                HStack(alignment: .firstTextBaseline, spacing: 7) {
                    Text(Double(plan.kcal).whole).font(.spot(42, .black, relativeTo: .largeTitle)).tracking(-1.2).foregroundStyle(Theme.text)
                    Text("kcal a day").font(.spot(17)).foregroundStyle(Theme.quiet)
                }
                Text(change).font(.spot(16)).foregroundStyle(Theme.quiet)
                HStack(spacing: 8) {
                    box("Protein", plan.protein, Theme.protein)
                    box("Carbs", plan.carbs, Theme.carbs)
                    box("Fat", plan.fat, Theme.fat)
                }
                if plan.inUse { Label("This is your target now", systemImage: "checkmark.circle.fill").font(.spot(16, .bold)).foregroundStyle(Theme.good) }
                if plan.underweight {
                    Label(
                        "Your weight is already below the healthy range for your height, so this keeps you where you are. A doctor or dietitian can help with what's right for you.",
                        systemImage: "exclamationmark.circle.fill"
                    )
                    .font(.spot(16)).foregroundStyle(Theme.text)
                }
                DisclosureGroup("How it's worked out", isExpanded: $explaining) {
                    VStack(alignment: .leading, spacing: 9) {
                        Text("At rest, your body uses about \(Double(plan.resting).whole) kcal a day. That's from your weight, height, age and sex, using the [Mifflin-St Jeor equation](https://pubmed.ncbi.nlm.nih.gov/2305711/).")
                        Text("With how active you are, that's about \(Double(plan.used).whole) kcal.")
                        Text("Protein is within the 1.4 to 2 g per kg of bodyweight that [sports nutrition research](https://pubmed.ncbi.nlm.nih.gov/28642676/) suggests for people who train. A quarter of your calories come from fat, and carbs make up the rest.")
                    }
                    .font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet).padding(.top, 8)
                }
                .font(.spot(16, .bold)).tint(Theme.lime)
                Text("This is an estimate for healthy adults, not medical advice. Check your weight after 2 or 3 weeks and adjust. If you're pregnant or breastfeeding, have a health condition, or have had an eating disorder, ask a doctor or dietitian instead.")
                    .font(.spot(13, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
            }
        }
    }

    private var change: String {
        if plan.change > 0 { return "\(plan.change) more than you use in a day" }
        return plan.change < 0 ? "\(-plan.change) less than you use in a day" : "About what you use in a day"
    }

    private func box(_ name: String, _ grams: Int, _ colour: Color) -> some View {
        VStack(alignment: .leading, spacing: 3) {
            Capsule().fill(colour).frame(width: 22, height: 4)
            Text("\(grams) g").font(.spot(18, .black)).foregroundStyle(Theme.text)
            Text(name).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
        .padding(12).frame(maxWidth: .infinity, alignment: .leading).background(Theme.raised.opacity(0.6), in: .rect(cornerRadius: 15))
        .accessibilityElement(children: .combine)
    }
}
