import PhotosUI
import SwiftUI

/// What to open the photo studio with.
struct PhotoStart: Identifiable, Hashable {
    var kind = Studio.Kind.workout
    /// A day, or a day and a meal like "2026-12-29:lunch". Nil is the latest.
    var which: String?
    var shape = "portrait"
    /// A photo you've just taken, to put it on.
    var photo: Data?
    var id = UUID()
}

/// Your workout or your food, on a photo: pick a picture, a style and a shape, then share it.
struct PhotoView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.scenePhase) private var phase
    var start: PhotoStart
    var close: () -> Void
    @State private var studio = Studio()
    @State private var picked: PhotosPickerItem?
    @State private var plain = false
    @State private var wording = false
    @State private var sharing: Finished?
    @State private var working = false
    /// Why there's nothing to put on a photo yet.
    @State private var nothing: String?

    struct Finished: Identifiable {
        var id = UUID()
        var jpeg: Data
    }

    var body: some View {
        GeometryReader { space in
            VStack(spacing: 0) {
                if !studio.live { top }
                HStack(spacing: 10) {
                    stage
                    if !studio.live { sources.frame(width: 72) }
                }
                .padding(.horizontal, studio.live ? 0 : 14)
                .frame(maxHeight: studio.live ? .infinity : min(max(space.size.height * 0.45, 230), 520))
                if !studio.live { controls }
            }
            .frame(maxWidth: studio.live ? .infinity : 700).frame(maxWidth: .infinity)
        }
        .background { (studio.live ? Color.black : Theme.background).ignoresSafeArea() }
        .overlay { if studio.live { LiveControls(studio: studio) } }
        .task {
            await show(start.kind, start.which)
            if let photo = start.photo { await studio.use(photo: photo) }
        }
        .onChange(of: studio.options) { studio.draw() }
        .onChange(of: picked) { _, now in
            guard let now else { return }
            picked = nil
            Task { await studio.use(photo: try? await now.loadTransferable(type: Data.self)) }
        }
        .onChange(of: phase) { _, now in if now != .active { studio.closeCamera() } }  // never left on behind your back
        .onDisappear { studio.closeCamera() }
        .sheet(isPresented: $wording) { PhotoWords(studio: studio) { which in Task { await show(studio.kind, which) } } }
        .sheet(item: $sharing) { SharePhoto(studio: studio, jpeg: $0.jpeg, done: close) }
        .fullScreenCover(isPresented: $plain) {
            PlainCamera { photo in
                plain = false
                if let photo { Task { await studio.use(photo: photo) } }
            }
            .ignoresSafeArea()
        }
    }

    // MARK: The picture

    private var top: some View {
        HStack(spacing: 6) {
            Button(action: close) { IconLabel(icon: "xmark", size: 19) }.buttonStyle(.plain).foregroundStyle(Theme.text).accessibilityLabel("Close").accessibilityIdentifier("close-photo")
            Picker("Photo of", selection: Binding { studio.kind } set: { kind in Task { await show(kind, nil) } }) {
                Text("Workout").tag(Studio.Kind.workout)
                Text("Meal").tag(Studio.Kind.meal)
            }
            .pickerStyle(.segmented)
            Color.clear.frame(width: 44, height: 44)
        }
        .padding(.horizontal, 8).padding(.vertical, 4)
    }

    private var stage: some View {
        ZStack {
            PageView(page: studio.page)
                .opacity(nothing == nil ? 1 : 0)
                .accessibilityElement().accessibilityLabel(words).accessibilityIdentifier("photo")
            if let nothing {
                Text(nothing).font(.spot(18)).foregroundStyle(Theme.quiet).multilineTextAlignment(.center).padding(24)
            } else if !studio.shown {
                ProgressView()
            } else if !studio.touched {
                Label("Drag to move, pinch to resize", systemImage: "arrow.up.and.down.and.arrow.left.and.right").font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.text)
                    .padding(.horizontal, 14).padding(.vertical, 9).background(Theme.background.opacity(0.8), in: .capsule)
                    .frame(maxHeight: .infinity, alignment: .top).padding(.top, 14).allowsHitTesting(false)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private var words: String { "Your \(studio.kind == .meal ? "meal" : "workout") photo: \(studio.options.title), \(studio.styles.first { $0.id == studio.options.style }?.name ?? "") style" }

    private var sources: some View {
        VStack(spacing: 8) {
            Button { Task { if await !studio.openCamera() { other() } } } label: { source("Camera", "camera") }.accessibilityIdentifier("camera")
            PhotosPicker(selection: $picked, matching: .images) { source("Photos", "photo.on.rectangle") }.accessibilityIdentifier("photos")
            ForEach(Studio.backdrops) { item in
                let on = studio.backdrop == item.id
                Button { Task { await studio.use(backdrop: item.id) } } label: {
                    Color.clear.overlay { BundlePicture(name: item.id) }.clipShape(.rect(cornerRadius: 15))
                        .overlay { RoundedRectangle(cornerRadius: 15).strokeBorder(on ? Theme.lime : .clear, lineWidth: 2.5) }.contentShape(.rect)
                }
                .accessibilityLabel("Use the \(item.name) picture").accessibilityAddTraits(on ? .isSelected : []).accessibilityIdentifier("backdrop-\(item.id)")
            }
        }
        .buttonStyle(.plain)
    }

    private func source(_ name: String, _ icon: String) -> some View {
        VStack(spacing: 6) {
            Image(systemName: icon).font(.system(size: 19, weight: .semibold))
            Text(name).font(.spot(13, .bold, relativeTo: .caption))
        }
        .foregroundStyle(Theme.text).frame(maxWidth: .infinity, maxHeight: .infinity).background(Theme.card, in: .rect(cornerRadius: 15)).contentShape(.rect)
    }

    // MARK: The buttons

    private var controls: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let problem = studio.problem {
                    Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame).padding(.horizontal, 16)
                }
                sizes.padding(.horizontal, 16)
                styles
                VStack(alignment: .leading, spacing: 12) {
                    Picker("Shape", selection: $studio.options.shape) { ForEach(Studio.shapes) { Text($0.name).tag($0.id) } }.pickerStyle(.segmented)
                    Button { wording = true } label: { RowLabel(name: "What it says", icon: "character.cursor.ibeam", detail: studio.options.title) }
                        .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 18)).accessibilityIdentifier("words")
                }
                .padding(.horizontal, 16)
                VStack(alignment: .leading, spacing: 9) {
                    Text("Colours").font(.spot(16, .bold)).foregroundStyle(Theme.text).padding(.horizontal, 16)
                    ScrollView(.horizontal) {
                        HStack(spacing: 8) { ForEach(Studio.looks) { look in Chip(name: look.name, on: studio.options.look == look.id) { studio.options.look = look.id } } }.padding(.horizontal, 16)
                    }
                    .scrollIndicators(.hidden)
                }
                Label("The picture is made on this phone, and stays here unless you share it.", systemImage: "lock.fill").font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet).padding(.horizontal, 16)
            }
            .padding(.top, 12).padding(.bottom, 10)
            .disabled(nothing != nil)
        }
        .scrollBounceBehavior(.basedOnSize)
        .safeAreaInset(edge: .bottom, spacing: 0) {
            HStack(spacing: 10) {
                Button { finish { sharing = Finished(jpeg: $0) } } label: { Label("Share", systemImage: "paperplane.fill") }.buttonStyle(BigButton()).accessibilityIdentifier("share-photo")
                Button { finish { jpeg in Task { await keep(jpeg) } } } label: { Label("Save", systemImage: "arrow.down.to.line") }.buttonStyle(BigButton(quiet: true)).frame(width: 128).accessibilityIdentifier("save-photo")
            }
            .disabled(working || !studio.shown || nothing != nil)
            .padding(.horizontal, 16).padding(.vertical, 10).background(Theme.background)
        }
    }

    private var sizes: some View {
        HStack(spacing: 12) {
            Picker("Move and resize", selection: $studio.movesWords) {
                Text("Stats").tag(true)
                Text("Photo").tag(false)
            }
            .pickerStyle(.segmented).fixedSize()
            Slider(value: Binding { min(max(studio.size.value, studio.size.least), studio.size.most) } set: { studio.resize($0) }, in: studio.size.least...studio.size.most) { sliding in if !sliding { studio.dropped() } }
                .accessibilityLabel("Size").accessibilityValue("\((studio.size.value * 100).whole) percent")
            Button("Reset") { studio.putBack() }.font(.spot(15, .bold)).foregroundStyle(studio.size.usual ? Theme.quiet.opacity(0.6) : Theme.lime).frame(minHeight: 44).contentShape(.rect)
                .buttonStyle(.plain).disabled(studio.size.usual)
        }
    }

    private var styles: some View {
        ScrollViewReader { reader in
            ScrollView(.horizontal) {
                HStack(spacing: 10) {
                    ForEach(studio.styles) { style in
                        let on = studio.options.style == style.id
                        Button { studio.options.style = style.id } label: {
                            VStack(spacing: 6) {
                                Color.clear.frame(width: 72, height: 90).overlay {
                                    if let thumb = studio.thumbs[style.id] { Image(uiImage: thumb).resizable().scaledToFill() } else { Theme.card }
                                }
                                .clipShape(.rect(cornerRadius: 13)).padding(3)
                                .overlay { RoundedRectangle(cornerRadius: 16).strokeBorder(on ? Theme.lime : .clear, lineWidth: 2.5) }
                                Text(style.name).font(.spot(13, .bold, relativeTo: .caption)).foregroundStyle(on ? Theme.text : Theme.quiet).lineLimit(1)
                            }
                            .contentShape(.rect)
                        }
                        .buttonStyle(.plain).id(style.id).accessibilityLabel("\(style.name) style").accessibilityAddTraits(on ? .isSelected : []).accessibilityIdentifier("style-\(style.id)")
                    }
                }
                .padding(.horizontal, 14)
            }
            .scrollIndicators(.hidden)
            .onChange(of: studio.options.style) { _, now in withAnimation { reader.scrollTo(now, anchor: .center) } }
        }
    }

    // MARK: Doing it

    private func show(_ kind: Studio.Kind, _ which: String?) async {
        if studio.options == Studio.Options() { studio.options.shape = start.shape }
        do {
            try await studio.show(kind, which, api: gym.api)
            nothing = nil
        } catch {
            if studio.shown || which != nil { studio.problem = error.localizedDescription } else { nothing = error.localizedDescription }
        }
    }

    private func other() {
        if PlainCamera.there { plain = true } else { studio.problem = "There's no camera here. Pick a photo instead." }
    }

    private func finish(_ next: @escaping (Data) -> Void) {
        working = true
        studio.problem = nil
        Task {
            defer { working = false }
            do { next(try await studio.finished()) } catch { studio.problem = "The picture couldn't be made. Try again." }
        }
    }

    private func keep(_ jpeg: Data) async {
        do {
            try await Studio.keep(jpeg)
            gym.say("Saved to your photos")
        } catch {
            studio.problem = error.localizedDescription
        }
    }
}

/// One of the pictures in Studio.bundle.
struct BundlePicture: View {
    var name: String
    private static var ready: [String: UIImage] = [:]

    var body: some View {
        if let image = Self.find(name) { Image(uiImage: image).resizable().scaledToFill() } else { Theme.card }
    }

    @MainActor private static func find(_ name: String) -> UIImage? {
        if let image = ready[name] { return image }
        let folder = Bundle.main.url(forResource: "Studio", withExtension: "bundle")
        guard let folder, let data = try? Data(contentsOf: folder.appendingPathComponent(name + ".webp")), let image = UIImage(data: data)?.preparingThumbnail(of: CGSize(width: 216, height: 384)) else { return nil }
        ready[name] = image
        return image
    }
}

/// Over the camera: a way out, the styles, the shutter, and the other camera.
struct LiveControls: View {
    var studio: Studio
    @State private var busy = false

    var body: some View {
        VStack(spacing: 18) {
            Button { studio.closeCamera() } label: { IconLabel(icon: "xmark", size: 19).background(.black.opacity(0.5), in: .circle) }
                .frame(maxWidth: .infinity, alignment: .leading).accessibilityLabel("Close the camera")
            if !studio.touched {
                Text("Drag to move, pinch to resize").font(.spot(15, .bold)).foregroundStyle(.white).padding(.horizontal, 15).padding(.vertical, 9).background(.black.opacity(0.55), in: .capsule).allowsHitTesting(false)
            }
            Spacer()
            ScrollViewReader { reader in
                ScrollView(.horizontal) {
                    HStack(spacing: 8) {
                        ForEach(studio.styles) { style in
                            Chip(name: style.name, on: studio.options.style == style.id) {
                                studio.options.style = style.id
                                withAnimation { reader.scrollTo(style.id, anchor: .center) }
                            }
                            .id(style.id)
                        }
                    }
                }
                .scrollIndicators(.hidden).scrollClipDisabled()
                .onAppear { reader.scrollTo(studio.options.style, anchor: .center) }
            }
            ZStack {
                Button { act { await studio.shoot() } } label: {
                    Circle().fill(.white).padding(7).overlay { Circle().stroke(.white, lineWidth: 4) }.frame(width: 80, height: 80).contentShape(.circle)
                }
                .accessibilityLabel("Take the photo")
                if studio.canFlip {
                    Button { act { await studio.flip() } } label: { IconLabel(icon: "arrow.triangle.2.circlepath.camera", size: 20).frame(width: 56, height: 56).background(.black.opacity(0.5), in: .circle) }
                        .frame(maxWidth: .infinity, alignment: .trailing).accessibilityLabel("Switch camera")
                }
            }
            .frame(height: 84)
        }
        .buttonStyle(.plain).foregroundStyle(.white).disabled(busy)
        .padding(.horizontal, 18).padding(.vertical, 12)
        .sensoryFeedback(.impact, trigger: studio.live)
    }

    private func act(_ action: @escaping () async -> Void) {
        busy = true
        Task {
            await action()
            busy = false
        }
    }
}

/// What the photo says: which workout, its name, how long it took, and what to show.
struct PhotoWords: View {
    @Environment(\.dismiss) private var dismiss
    @Bindable var studio: Studio
    var show: (String) -> Void
    @State private var caption: String?
    @State private var copied = false

    var body: some View {
        let meal = studio.kind == .meal
        NavigationStack {
            Form {
                Section {
                    Picker(meal ? "Meal" : "Workout", selection: Binding { studio.chosen } set: { show($0) }) { ForEach(studio.choices) { Text($0.label).tag($0.value) } }
                    LabeledContent("Name") {
                        TextField(studio.details?.title ?? "", text: $studio.options.title).multilineTextAlignment(.trailing)
                            .onChange(of: studio.options.title) { _, now in if now.count > 40 { studio.options.title = String(now.prefix(40)) } }
                    }
                    if !meal {
                        LabeledContent("Minutes") { SmallBox(unit: "min", whole: true, name: "Minutes", value: Binding { studio.options.minutes.map(Double.init) } set: { studio.options.minutes = $0.map { Int($0) } }).frame(width: 120) }
                        LabeledContent("Spotted by") {
                            TextField("Their name", text: $studio.options.spotter).multilineTextAlignment(.trailing).accessibilityIdentifier("spotter")
                                .onChange(of: studio.options.spotter) { _, now in if now.count > 24 { studio.options.spotter = String(now.prefix(24)) } }
                        }
                    }
                } footer: {
                    if !meal { Text(studio.details?.minutes == nil ? "Leave the minutes empty to leave them off." : "The time is from your first set to your last. Change it if it's off.").font(.spot(14, relativeTo: .footnote)) }
                }
                .listRowBackground(Theme.card)
                Section("Show") {
                    if !meal {
                        let records = studio.details?.records?.isEmpty == false, streak = (studio.details?.streak ?? 0) > 0
                        Toggle(records ? "Records" : "Records (none this time)", isOn: $studio.options.records).disabled(!records)
                        Toggle(streak ? "Streak" : "Streak (not on one)", isOn: $studio.options.streak).disabled(!streak)
                    }
                    Toggle(meal ? "Foods" : "Exercises", isOn: $studio.options.exercises)
                }
                .tint(Theme.lime).listRowBackground(Theme.card)
                Section {
                    TextField("Caption", text: Binding { caption ?? studio.written } set: { caption = $0 }, axis: .vertical).lineLimit(3...8)
                    Button(copied ? "Copied" : "Copy caption", systemImage: copied ? "checkmark" : "doc.on.doc") {
                        UIPasteboard.general.string = caption ?? studio.written
                        copied = true
                    }
                } header: { Text("Caption") } footer: { Text("Apps leave out words sent with a picture, so paste this under your post.").font(.spot(14, relativeTo: .footnote)) }
                .listRowBackground(Theme.card)
            }
            .font(.spot(17)).foregroundStyle(Theme.text)
            .scrollContentBackground(.hidden).screen()
            .navigationTitle("What it says").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
        .presentationDetents([.medium, .large]).presentationBackground(Theme.background)
    }
}

/// Where to share it: your story, your posts, or out of the app.
struct SharePhoto: View {
    @Environment(Gym.self) private var gym
    @Environment(Social.self) private var social
    @Environment(\.dismiss) private var dismiss
    var studio: Studio
    var jpeg: Data
    /// Closes the studio once it's shared.
    var done: () -> Void
    @State private var caption = ""
    @State private var story = true
    @State private var post = true
    @State private var sending = false
    @State private var out: Out?
    @State private var problem: String?
    @State private var saved = false

    private struct Out: Identifiable {
        var url: URL
        var id: URL { url }
    }

    var body: some View {
        let state = social.home?.state ?? "no"
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    if let image = UIImage(data: jpeg) {
                        Image(uiImage: image).resizable().scaledToFit().frame(maxHeight: 260).clipShape(.rect(cornerRadius: 18)).frame(maxWidth: .infinity).accessibilityLabel("The picture you're sharing")
                    }
                    if state == "on" {
                        TextField("Add a caption", text: $caption, axis: .vertical).lineLimit(1...4).font(.spot(17)).padding(.horizontal, 16).padding(.vertical, 14).background(Theme.raised, in: .rect(cornerRadius: 16))
                            .onChange(of: caption) { _, now in if now.count > 200 { caption = String(now.prefix(200)) } }.accessibilityIdentifier("caption")
                        VStack(spacing: 0) {
                            place("Your story", "Gone after 24 hours", "clock.fill", $story)
                            place("Post", "Stays in the feed and on your profile", "square.grid.2x2.fill", $post)
                        }
                        .background(Theme.card, in: .rect(cornerRadius: 20))
                        let friends = social.home?.friends ?? []
                        if friends.isEmpty {
                            NavigationLink { FriendsView() } label: { Text("No one can see it yet. ").foregroundStyle(Theme.quiet) + Text("Add a friend").foregroundStyle(Theme.lime) + Text(" and ask them to share back.").foregroundStyle(Theme.quiet) }.font(.spot(16)).multilineTextAlignment(.leading)
                        } else {
                            Text("Only friends can see this: \(listed(friends))").font(.spot(16)).foregroundStyle(Theme.quiet)
                        }
                        if let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                        Button(action: share) { if sending { ProgressView().tint(Theme.onLime) } else { Label("Share", systemImage: "paperplane.fill") } }
                            .buttonStyle(BigButton()).disabled(sending || !(story || post)).accessibilityIdentifier("share-in-app")
                    } else if state == "ask" {
                        NavigationLink { JoinFeedView() } label: { RowLabel(name: "Share with friends in the app", icon: "person.2.fill", detail: "Turn on") }.buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20))
                    }
                    VStack(spacing: 0) {
                        Button { send() } label: { RowLabel(name: "Instagram and more", icon: "square.and.arrow.up") }.accessibilityIdentifier("share-out")
                        Button { Task { await keep() } } label: { RowLabel(name: saved ? "Saved to your photos" : "Save to your photos", icon: saved ? "checkmark" : "arrow.down.to.line", opens: "") }.disabled(saved)
                    }
                    .buttonStyle(.plain).background(Theme.card, in: .rect(cornerRadius: 20))
                    if state != "on", let problem { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame) }
                }
                .padding(16).column()
            }
            .scrollDismissesKeyboard(.interactively)
            .screen()
            .navigationTitle("Share").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
            .sheet(item: $out) { ShareSheet(items: [$0.url]).presentationDetents([.medium, .large]) }
        }
        .presentationBackground(Theme.background)
    }

    private func place(_ name: String, _ note: String, _ icon: String, _ on: Binding<Bool>) -> some View {
        Toggle(isOn: on) {
            HStack(spacing: 13) {
                Image(systemName: icon).font(.system(size: 17, weight: .bold)).foregroundStyle(Theme.lime).frame(width: 26)
                VStack(alignment: .leading, spacing: 1) {
                    Text(name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    Text(note).font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                }
            }
        }
        .tint(Theme.lime).padding(.horizontal, 16).padding(.vertical, 11)
    }

    private func share() {
        sending = true
        problem = nil
        Task {
            defer { sending = false }
            do {
                let small = try await studio.small(), title = studio.options.title
                try await social.api.share(photo: small, title: title.isEmpty ? studio.details?.title ?? "" : title, caption: caption, story: story, post: post)
                gym.say(story && post ? "Shared to your story and posts" : story ? "Shared to your story" : "Posted")
                dismiss()
                done()
                await social.refresh()
            } catch {
                problem = error.localizedDescription
            }
        }
    }

    /// Only the picture goes: with words as well, some apps leave themselves off the list.
    private func send() {
        let file = FileManager.default.temporaryDirectory.appendingPathComponent("spot-me-bro-\(studio.details?.day ?? "photo").jpg")
        do {
            try jpeg.write(to: file, options: .atomic)
            out = Out(url: file)
        } catch {
            problem = "The picture couldn't be shared. Try saving it instead."
        }
    }

    private func keep() async {
        problem = nil
        do {
            try await Studio.keep(jpeg)
            saved = true
        } catch {
            problem = error.localizedDescription
        }
    }
}
