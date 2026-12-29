import SwiftUI

/// Your goal, size and training, which the calorie target, bodyweight badges and averages are worked out from.
struct DetailsView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var saved: (Me) -> Void = { _ in }
    @State private var me: Me?
    @State private var details: Me.Details?
    @State private var saving = false
    @State private var problem: String?
    /// The target worked out after saving.
    @State private var target: FoodPlan?

    var body: some View {
        // The target takes this screen's place, so leaving it goes back to where you came from.
        if let target { YourTargetView(plan: target) { dismiss() } } else { form }
    }

    private var form: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 14) {
                if let me, let details {
                    Text("Nobody else ever sees this.").font(.spot(17)).foregroundStyle(Theme.quiet)
                    cards("Your goal", me.choices.goal, details.goal) { self.details?.goal = $0 }
                    sizes
                    VStack(alignment: .leading, spacing: 10) {
                        title("Sex")
                        Picker("Sex", selection: Binding { details.sex ?? "" } set: { self.details?.sex = $0.isEmpty ? nil : $0 }) {
                            ForEach(me.choices.sex) { Text($0.name).tag($0.key) }
                            Text("Rather not say").tag("")
                        }
                        .pickerStyle(.segmented)
                        hint("Only used to work out your calories and what people like you usually lift.")
                    }
                    cards("How active are you?", me.choices.activity, details.activity) { self.details?.activity = $0 }
                    Card {
                        VStack(alignment: .leading, spacing: 8) {
                            Toggle("Count my lifts in other people's averages", isOn: Binding { details.inAverages } set: { self.details?.inAverages = $0 })
                                .font(.spot(17, .bold)).foregroundStyle(Theme.text).tint(Theme.lime)
                            hint("Averages only appear once at least 2 people are in them, and never show names. You can see averages either way.")
                        }
                    }
                } else {
                    Waiting(problem: problem) { await load() }
                }
            }
            .padding(16).column()
        }
        .scrollDismissesKeyboard(.interactively)
        .screen()
        .footer {
            if details != nil {
                if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                Button(action: save) { if saving { ProgressView().tint(Theme.onLime) } else { Text("Save") } }
                    .buttonStyle(BigButton()).disabled(saving).accessibilityIdentifier("save-details")
            }
        }
        .navigationTitle("About you").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func title(_ words: String) -> some View { Text(words).font(.spot(18, .black)).foregroundStyle(Theme.text).accessibilityAddTraits(.isHeader) }
    private func hint(_ words: String) -> some View { Text(words).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet) }

    private func cards(_ name: String, _ choices: [Me.Choice], _ picked: String?, _ pick: @escaping (String) -> Void) -> some View {
        VStack(alignment: .leading, spacing: 9) {
            title(name)
            ForEach(choices) { choice in
                let on = choice.key == picked
                Button { pick(choice.key) } label: {
                    HStack {
                        VStack(alignment: .leading, spacing: 2) {
                            Text(choice.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                            Text(choice.about).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                        }
                        .multilineTextAlignment(.leading)
                        Spacer(minLength: 8)
                        Image(systemName: on ? "checkmark.circle.fill" : "circle").font(.system(size: 24)).foregroundStyle(on ? Theme.lime : Theme.line)
                    }
                    .padding(15).background(on ? Theme.limeSoft : Theme.card, in: .rect(cornerRadius: 18))
                    .overlay { RoundedRectangle(cornerRadius: 18).strokeBorder(on ? Theme.lime : .clear, lineWidth: 1.5) }
                    .contentShape(.rect)
                }
                .buttonStyle(.plain).accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(.top, 6)
    }

    private var sizes: some View {
        VStack(alignment: .leading, spacing: 14) {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 8) { title("Weight"); box("kg", false, "Weight in kilograms", \.bodyweight) }
                VStack(alignment: .leading, spacing: 8) { title("Age"); box("years", true, "Age", \.age) }
            }
            VStack(alignment: .leading, spacing: 8) {
                HStack {
                    title("Height")
                    if let centimetres { Text("\(centimetres) cm").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet) }
                }
                HStack(spacing: 12) {
                    box("ft", true, "Height, feet", \.heightFeet)
                    box("in", true, "Height, inches", \.heightInches)
                }
            }
            VStack(alignment: .leading, spacing: 8) {
                title("How long have you been lifting?")
                HStack(spacing: 12) {
                    box("yrs", true, "Lifting, years", \.liftingYears)
                    box("mo", true, "Lifting, months", \.liftingMonths)
                }
                hint("Training regularly, without a long break. We'll show what people like you usually lift.")
            }
        }
        .padding(.top, 6)
    }

    private var centimetres: Int? {
        guard let feet = details?.heightFeet else { return nil }
        return Int(((feet * 12 + (details?.heightInches ?? 0)) * 2.54).rounded())
    }

    private func box(_ unit: String, _ whole: Bool, _ name: String, _ key: WritableKeyPath<Me.Details, Double?>) -> some View {
        SmallBox(unit: unit, whole: whole, name: name, fill: Theme.card, value: Binding { details?[keyPath: key] } set: { details?[keyPath: key] = $0 })
    }

    private func load() async {
        guard me == nil else { return }
        problem = nil
        do {
            let found = try await gym.api.me()
            me = found
            details = found.details
        } catch {
            problem = error.localizedDescription
        }
    }

    private func save() {
        guard let details else { return }
        saving = true
        problem = nil
        Task {
            defer { saving = false }
            do {
                let fresh = try await gym.api.save(details)
                me = fresh
                saved(fresh)
                await gym.refresh()
                gym.say("Saved")
                if let plan = fresh.plan, !plan.inUse { target = plan } else { dismiss() }
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// What to eat each day for your goal, right after you've filled in your details.
struct YourTargetView: View {
    @Environment(Gym.self) private var gym
    var plan: FoodPlan
    var done: () -> Void
    @State private var using = false

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                PlanCard(plan: plan)
                if !plan.inUse { Button("Use this target", action: use).buttonStyle(BigButton()).disabled(using).accessibilityIdentifier("use-target") }
                Button(plan.inUse ? "Done" : "Not now", action: done).buttonStyle(BigButton(quiet: true))
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle("Your daily target").navigationBarTitleDisplayMode(.inline)
    }

    private func use() {
        using = true
        Task {
            defer { using = false }
            do {
                try await gym.api.useSuggestedTargets()
                await gym.refresh()
                gym.say("\(Double(plan.kcal).whole) kcal a day is your target now")
                done()
            } catch {
                gym.meet(error)
            }
        }
    }
}
