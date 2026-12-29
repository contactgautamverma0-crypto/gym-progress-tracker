import PhotosUI
import SwiftUI

/// Take a photo of your food, pick what it is, check the portion, and come back for the next thing on the plate.
struct ScannerView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.dismiss) private var dismiss
    var day: String
    var meal: String
    var added: (FoodAdded) -> Void
    /// Opens the photo studio with this meal, like "2026-12-29:lunch", on the photo you just took.
    var share: (String, Data) -> Void
    @State private var scanner = Scanner()
    @State private var picked: PhotosPickerItem?
    @State private var shooting = false
    @State private var all = false
    @State private var searching: Searching?
    /// The meal you last added something to.
    @State private var into = ""
    @State private var begun = false

    private struct Searching: Identifiable {
        var words: String
        var id: String { words }
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    stage
                    if let problem = scanner.problem {
                        Card {
                            VStack(alignment: .leading, spacing: 10) {
                                Text(problem).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                if scanner.photo != nil { Button("Try again") { Task { await scanner.look(at: scanner.look?.spot, api: gym.api) } }.buttonStyle(ChipStyle(resting: Theme.raised)) }
                            }
                        }
                    }
                    if let look = scanner.look { results(look) }
                    buttons
                    about.padding(.top, 10)
                }
                .padding(16).column()
            }
            .screen()
            .background { PageView(page: scanner.page).frame(width: 2, height: 2).opacity(0.02).accessibilityHidden(true) }
            .navigationTitle("Scan food").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button(scanner.added.isEmpty ? "Cancel" : "Done") { dismiss() } } }
            .task {
                guard !begun else { return }  // it runs again each time you come back from checking a portion
                begun = true
                scanner.open()
                await scanner.check(gym.api)
                await scanner.warmUp()
                #if DEBUG
                // A test's photo, because a simulated iPhone has no camera and no food in its library.
                if let path = ProcessInfo.processInfo.environment["SPOT_SCAN"], let url = URL(string: path, relativeTo: gym.server) {
                    try? await Task.sleep(for: .seconds(4))
                    scan(try? await URLSession.shared.data(from: url).0)
                }
                #endif
            }
            .onChange(of: picked) { _, now in
                guard let now else { return }
                picked = nil
                Task { scan(try? await now.loadTransferable(type: Data.self)) }
            }
            .fullScreenCover(isPresented: $shooting) {
                PlainCamera { photo in
                    shooting = false
                    if let photo { scan(photo.jpegData(compressionQuality: 0.95)) }
                }
                .ignoresSafeArea()
            }
            .sheet(item: $searching) { FoodSearchView(meal: meal, day: day, words: $0.words, added: added) }
        }
        .presentationBackground(Theme.background)
        .interactiveDismissDisabled(scanner.busy != nil)
    }

    private func scan(_ photo: Data?) {
        all = false
        Task { await scanner.scan(photo, api: gym.api) }
    }

    // MARK: The photo

    private var stage: some View {
        ZStack {
            if let photo = scanner.photo {
                Image(uiImage: photo).resizable().scaledToFit()
                    .overlay {
                        GeometryReader { space in
                            if let spot = scanner.look?.spot {
                                let part = Scanner.around(spot, in: space.size)
                                RoundedRectangle(cornerRadius: 16).strokeBorder(Theme.lime, lineWidth: 3).frame(width: part.width, height: part.height).position(x: part.midX, y: part.midY)
                            }
                            Color.clear.contentShape(.rect).onTapGesture { tap in
                                guard scanner.look != nil else { return }
                                Task { await scanner.look(at: CGPoint(x: tap.x / space.size.width, y: tap.y / space.size.height), api: gym.api) }
                            }
                        }
                    }
                    .overlay { if let busy = scanner.busy { working(busy) } }
                    .clipShape(.rect(cornerRadius: 24))
                    .accessibilityElement().accessibilityLabel("Your photo").accessibilityHint("Tap a food to look closer at it").accessibilityIdentifier("scan-photo")
            } else {
                VStack(spacing: 14) {
                    Image(systemName: "camera.viewfinder").font(.system(size: 52, weight: .light)).foregroundStyle(Theme.lime)
                    Text("Shoot from above, with the food filling most of the photo.").font(.spot(18)).foregroundStyle(Theme.quiet).multilineTextAlignment(.center)
                }
                .padding(30).frame(maxWidth: .infinity, minHeight: 300).background(Theme.card, in: .rect(cornerRadius: 24))
            }
        }
        .frame(maxWidth: .infinity)
    }

    private func working(_ busy: Scanner.Busy) -> some View {
        ZStack {
            Theme.background.opacity(0.72)
            VStack(spacing: 12) {
                if case .downloading(let share) = busy {
                    Text("Downloading the scanner").font(.spot(18, .black)).foregroundStyle(Theme.text)
                    Meter(share: share, height: 9).frame(maxWidth: 220)
                    Text("\((share * 100).whole)%. Only the first time.").font(.spot(16)).foregroundStyle(Theme.quiet).monospacedDigit()
                } else {
                    ProgressView().controlSize(.large).tint(Theme.lime)
                    Text(busy == .preparing ? "Getting the scanner ready" : busy == .lookingCloser ? "Looking closer" : "Looking at your food").font(.spot(18, .black)).foregroundStyle(Theme.text)
                }
            }
            .padding(24)
        }
        .accessibilityElement(children: .combine).accessibilityIdentifier("scan-busy")
    }

    // MARK: What it might be

    @ViewBuilder private func results(_ look: Scanner.Look) -> some View {
        HStack(spacing: 10) {
            Label("More than one food? Tap it in the photo.", systemImage: "viewfinder").font(.spot(15)).foregroundStyle(Theme.quiet)
            Spacer(minLength: 0)
            if look.spot != nil { Button("Whole photo") { scanner.wholePhoto() }.buttonStyle(ChipStyle(resting: Theme.raised)).fixedSize() }
        }
        SectionTitle(words: heading(look)).padding(.top, 4).accessibilityIdentifier("scan-heading")
        if !look.food { Text("Try again closer, with more light. If it is food, it might be one of these.").font(.spot(16)).foregroundStyle(Theme.quiet) }
        VStack(spacing: 8) {
            ForEach(look.guesses.prefix(all ? 12 : 5)) { guess in
                if let choice = scanner.choices[guess.label] {
                    let first = guess.id == look.guesses.first?.id && look.food && guess.chance >= Scanner.sure
                    if let food = choice.food {
                        NavigationLink {
                            FoodItemView(food: food, dish: guess.label, name: choice.name, day: day, meal: meal, scanned: true) { answer in
                                scanner.add(guess.label)
                                into = answer.meal.lowercased()
                                added(answer)
                            }
                        } label: { row(guess, choice, first) }
                            .buttonStyle(.plain).accessibilityIdentifier("guess-\(guess.label)")
                    } else {
                        Button { searching = Searching(words: choice.name) } label: { row(guess, choice, first) }.buttonStyle(.plain).accessibilityIdentifier("guess-\(guess.label)")
                    }
                }
            }
        }
        HStack(spacing: 9) {
            if !all, look.guesses.count > 5 { Button("More guesses", systemImage: "plus") { withAnimation { all = true } }.buttonStyle(ChipStyle()) }
            Button("Search instead", systemImage: "magnifyingglass") { searching = Searching(words: "") }.buttonStyle(ChipStyle())
        }
        if !scanner.added.isEmpty, let photo = scanner.picture {
            HStack(spacing: 10) {
                Button("Done") { dismiss() }.buttonStyle(BigButton())
                Button("Share this meal") {
                    dismiss()
                    share("\(day):\(into)", photo)
                }
                .buttonStyle(BigButton(quiet: true)).accessibilityIdentifier("share-meal")
            }
            .padding(.top, 6)
        }
    }

    private func heading(_ look: Scanner.Look) -> String {
        guard look.food else { return "I can't see any food here" }
        guard let best = look.guesses.first, best.chance >= Scanner.sure, let name = scanner.choices[best.label]?.name else { return "Is it one of these?" }
        return "\(name)?"
    }

    private func row(_ guess: Scanner.Guess, _ choice: Scanner.Choice, _ first: Bool) -> some View {
        let done = scanner.added.contains(guess.label), percent = guess.chance < 0.01 ? "<1%" : "\(Int((guess.chance * 100).rounded()))%"
        let detail = done ? "Added. Tap to add more." : choice.food == nil ? "Search for it" : [choice.serving, choice.kcal.map { "\($0.whole) kcal" }].compactMap { $0 }.joined(separator: ", ")
        return HStack(spacing: 13) {
            FoodPicture(path: choice.picture)
            VStack(alignment: .leading, spacing: 2) {
                Text(choice.name).font(.spot(17, .black)).foregroundStyle(Theme.text)
                Text(detail).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
            }
            .multilineTextAlignment(.leading)
            Spacer(minLength: 4)
            if done { Image(systemName: "checkmark.circle.fill").font(.system(size: 22)).foregroundStyle(Theme.lime) } else {
                Text(percent).font(.spot(16, .black)).foregroundStyle(first ? Theme.lime : Theme.quiet).accessibilityLabel("\(percent) likely")
            }
        }
        .padding(11).background(first ? Theme.limeSoft : Theme.card, in: .rect(cornerRadius: 20))
        .overlay { RoundedRectangle(cornerRadius: 20).strokeBorder(first ? Theme.lime.opacity(0.5) : .clear, lineWidth: 1.5) }
        .contentShape(.rect)
    }

    // MARK: Buttons, and what it does

    private var buttons: some View {
        let again = scanner.photo != nil
        return VStack(spacing: 10) {
            if PlainCamera.there { Button(again ? "Take another photo" : "Take a photo", systemImage: "camera.fill") { shooting = true }.buttonStyle(BigButton(quiet: again)).accessibilityIdentifier("take-photo") }
            PhotosPicker(selection: $picked, matching: .images) { Label("Choose a photo", systemImage: "photo.on.rectangle") }.buttonStyle(BigButton(quiet: again || PlainCamera.there)).accessibilityIdentifier("choose-photo")
        }
        .disabled(scanner.busy != nil)
        .padding(.top, 4)
    }

    private var about: some View {
        VStack(alignment: .leading, spacing: 14) {
            fact("lock.fill", scanner.downloaded ? "Your photo stays on your phone." : "Your photo stays on your phone. The first scan downloads the scanner\(scanner.about.map { " (\($0.megabytes) MB, so use Wi-Fi)" } ?? ""), then it's kept for next time.")
            if let known = scanner.about {
                fact("lightbulb.fill", "It knows \(Double(known.foods).whole) foods.\(score(known)) A photo can't weigh food, so check the portion.")
            }
            if !scanner.learned.isEmpty {
                HStack(alignment: .top) {
                    fact("clock.arrow.circlepath", "It remembers how your photos of foods you add look, so it gets better at your meals. That stays on this phone too.")
                    Button("Forget them") { scanner.forgetLearned() }.font(.spot(15, .bold)).foregroundStyle(Theme.lime).frame(minHeight: 44).buttonStyle(.plain).fixedSize()
                }
            }
        }
    }

    private func score(_ known: Scanner.About) -> String {
        guard let photos = known.photos, let first = known.first, let five = known.firstFive else { return "" }
        return " On \(Double(photos).whole) test photos, mostly of Asian and Mexican dishes, its first guess was right \((first * 100).whole)% of the time, and the right food was in its first five \((five * 100).whole)% of the time."
    }

    private func fact(_ icon: String, _ words: String) -> some View {
        HStack(alignment: .top, spacing: 11) {
            Image(systemName: icon).font(.system(size: 14, weight: .bold)).foregroundStyle(Theme.quiet).frame(width: 20)
            Text(words).font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
        }
        .accessibilityElement(children: .combine)
    }
}
