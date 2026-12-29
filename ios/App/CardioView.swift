import SwiftUI

/// Pick a machine, and what you've done lately.
struct CardioView: View {
    @Environment(Gym.self) private var gym
    @State private var log: CardioLog? = Shelf.read("cardio")
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let log {
                    if log.week.minutes > 0 {
                        Card {
                            HStack {
                                Stat(value: "\(log.week.minutes)", label: "minutes this week")
                                if log.week.km > 0 { Stat(value: "\(log.week.km.plain) km", label: "this week") }
                            }
                        }
                    }
                    LazyVGrid(columns: [GridItem(.adaptive(minimum: 104), spacing: 10)], spacing: 10) {
                        ForEach(log.kinds) { kind in
                            NavigationLink { CardioForm(key: kind.key, name: kind.name) } label: {
                                VStack(spacing: 8) {
                                    AsyncImage(url: gym.api.picture(kind.picture)) { $0.resizable().scaledToFill() } placeholder: { Theme.raised }
                                        .frame(width: 76, height: 76).clipShape(.rect(cornerRadius: 18)).accessibilityHidden(true)
                                    Text(kind.name).font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.text)
                                        .lineLimit(2, reservesSpace: true).multilineTextAlignment(.center)
                                }
                                .padding(.vertical, 12).padding(.horizontal, 6).frame(maxWidth: .infinity)
                                .background(Theme.card, in: .rect(cornerRadius: 20))
                            }
                            .buttonStyle(.plain)
                            .accessibilityIdentifier("machine-\(kind.key)")
                        }
                    }
                    if !log.sessions.isEmpty {
                        SectionTitle(words: "Lately").padding(.top, 6)
                        ForEach(log.sessions) { row($0) }
                    }
                } else if let problem {
                    Text(problem).font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 40)
                } else {
                    ProgressView().frame(maxWidth: .infinity).padding(.top, 80)
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle("Cardio")
        .navigationBarTitleDisplayMode(.inline)
        .task { await load() }
    }

    private func row(_ item: CardioSession) -> some View {
        Card(padding: 14) {
            HStack {
                VStack(alignment: .leading, spacing: 2) {
                    Text(item.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    Text("\(Day.words(item.day)) · \(item.words)").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                }
                Spacer()
                Button {
                    Task {
                        do { try await gym.api.delete(cardio: item.id) } catch { gym.say(error.localizedDescription, .problem) }
                        await load()
                        await gym.refresh()
                    }
                } label: { Image(systemName: "trash").frame(width: 44, height: 44) }
                    .buttonStyle(.plain).foregroundStyle(Theme.quiet).accessibilityLabel("Delete \(item.name), \(item.words)")
            }
        }
    }

    private func load() async {
        do {
            let fresh = try await gym.api.cardio()
            log = fresh
            Shelf.write("cardio", fresh)
        } catch {
            problem = error.localizedDescription
        }
    }
}

/// The time, then what that machine shows, filled in from last time.
struct CardioForm: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    @AppStorage("health") private var health = false
    var key: String
    var name: String
    @State private var kind: CardioKind?
    @State private var minutes = 30.0
    @State private var answers: [String: Double] = [:]
    @State private var id = UUID().uuidString
    @State private var sending = false
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(spacing: 14) {
                if let kind {
                    AsyncImage(url: gym.api.picture(kind.picture)) { $0.resizable().scaledToFit() } placeholder: { Theme.card }
                        .frame(height: 170).clipShape(.rect(cornerRadius: 24)).accessibilityHidden(true)
                    Card {
                        VStack(spacing: 16) {
                            NumberDial(label: "Time", unit: "min", least: 1, most: 600, step: 5, start: 30, whole: true, value: Binding { minutes } set: { minutes = $0 ?? 0 })
                            ForEach(kind.asks) { ask in
                                Divider().overlay(Theme.line.opacity(0.5))
                                NumberDial(
                                    label: ask.label, unit: ask.unit, least: ask.least, most: ask.most, step: ask.step, start: ask.start, whole: ask.whole,
                                    value: Binding { answers[ask.key] } set: { answers[ask.key] = $0 })
                            }
                        }
                    }
                    Text("Only the time is needed. Leave out anything you didn't note.").font(.spot(15, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                    if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                    Button(action: send) { if sending { ProgressView().tint(Theme.onLime) } else { Text("Log \(name.lowercased())") } }
                        .buttonStyle(BigButton()).disabled(sending || minutes < 1)
                        .accessibilityIdentifier("log-cardio")
                } else if let problem {
                    Text(problem).font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 40)
                } else {
                    ProgressView().padding(.top, 80)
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

    private func load() async {
        guard kind == nil else { return }
        let kept: CardioLog? = Shelf.read("cardio")
        do {
            let fresh = try await gym.api.cardio()
            Shelf.write("cardio", fresh)
            fill(fresh)
        } catch {
            if let kept { fill(kept) } else { problem = error.localizedDescription }
        }
    }

    private func fill(_ log: CardioLog) {
        guard let found = log.kinds.first(where: { $0.key == key }) else { return }
        minutes = found.last["minutes"] ?? 30
        answers = found.last.filter { $0.key != "minutes" }
        kind = found
    }

    private func send() {
        sending = true
        problem = nil
        Task {
            defer { sending = false }
            do {
                let answer = try await gym.api.log(cardio: key, id: id, answers: answers.merging(["minutes": minutes]) { $1 })
                id = UUID().uuidString
                let badge = answer.badges.first.map { ". Badge unlocked: \($0)" } ?? ""
                gym.say("\(answer.name): \(answer.words)\(badge)", answer.badges.isEmpty ? .good : .record)
                if health {
                    let activity = Health.activity(for: key), end = Date.now
                    _ = try? await Health.save(from: end.addingTimeInterval(-minutes * 60), to: end, as: activity.type, outdoors: activity.outdoors)
                }
                await gym.refresh()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// A number with − and +, that you can also type. Empty means you didn't note it.
struct NumberDial: View {
    var label: String
    var unit: String
    var least: Double
    var most: Double
    var step: Double
    var start: Double
    var whole: Bool
    @Binding var value: Double?
    @State private var typing = ""
    @FocusState private var focused: Bool

    var body: some View {
        HStack(spacing: 6) {
            VStack(alignment: .leading, spacing: 0) {
                Text(label).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                if !unit.isEmpty { Text(unit).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet) }
            }
            Spacer(minLength: 4)
            if step > 0 { key("minus", -step) }
            TextField("–", text: $typing)
                .keyboardType(whole ? .numberPad : .decimalPad).focused($focused).multilineTextAlignment(.center)
                .font(.spot(28, .black, relativeTo: .title)).foregroundStyle(Theme.text)
                .frame(width: step > 0 ? 78 : 130).frame(minHeight: 48)
                .background { if step == 0 { RoundedRectangle(cornerRadius: 14).fill(Theme.raised) } }
                .accessibilityLabel(unit.isEmpty ? label : "\(label) in \(unit)")
            if step > 0 { key("plus", step) }
        }
        .onAppear { typing = value?.plain ?? "" }
        .onChange(of: value) { _, now in if !focused { typing = now?.plain ?? "" } }
        .onChange(of: typing) { _, now in
            guard focused else { return }
            value = Double(now.replacingOccurrences(of: ",", with: ".")).map { min(most, $0) }
        }
        .onChange(of: focused) { _, now in if !now { typing = value?.plain ?? "" } }
        .toolbar {
            ToolbarItemGroup(placement: .keyboard) {
                if focused { Spacer(); Button("Done") { focused = false }.font(.spot(17, .bold)) }
            }
        }
    }

    private func key(_ icon: String, _ by: Double) -> some View {
        Button {
            focused = false
            value = value.map { min(most, max(least, (($0 + by) / abs(by)).rounded() * abs(by))) } ?? start
        } label: { DialKey(icon: icon) }
        .buttonRepeatBehavior(.enabled).buttonStyle(.plain)
        .accessibilityLabel(by > 0 ? "More \(label.lowercased())" : "Less \(label.lowercased())")
    }
}
