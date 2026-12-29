import SwiftUI

/// Your username, signing out, your data, and deleting it all.
struct AccountView: View {
    @Environment(Gym.self) private var gym
    @State var me: Me?
    var changed: (Me) -> Void
    @State private var username = ""
    @State private var typed = ""
    @State private var working = false
    @State private var problem: String?
    @State private var signingOut = false
    @State private var removing = false
    @State private var deleting = false
    @State private var file: Exported?

    private struct Exported: Identifiable {
        var url: URL
        var id: URL { url }
    }

    init(me: Me?, changed: @escaping (Me) -> Void) {
        _me = State(initialValue: me)
        _username = State(initialValue: me?.username ?? "")
        self.changed = changed
    }

    var body: some View {
        List {
            if let me {
                Section {
                    TextField("Username", text: $username).textInputAutocapitalization(.never).autocorrectionDisabled().submitLabel(.done).accessibilityIdentifier("username")
                    Button("Change username") { run { take(try await gym.api.rename(to: username.trimmingCharacters(in: .whitespaces)), "Username changed") } }
                        .disabled(working || username.trimmingCharacters(in: .whitespaces) == me.username || username.isEmpty)
                } header: {
                    Text("Username")
                } footer: {
                    foot("People see it when you share your progress with them, and type it to share theirs with you. Letters, numbers, dots, dashes and underscores.")
                }
                .listRowBackground(Theme.card)
                Section {
                    if let email = me.email { LabeledContent("Google", value: email).lineLimit(1) }
                    Button("Sign out everywhere else") { signingOut = true }.disabled(working)
                } header: {
                    Text("Signing in")
                } footer: {
                    foot("Signed in on a phone or computer that isn't yours? This signs out everywhere except here.")
                }
                .listRowBackground(Theme.card)
                Section {
                    Button("Export your sets") { export("sets") }
                    Button("Export your cardio") { export("cardio") }
                    if me.sample { Button("Remove the sample workouts") { removing = true } }
                    if me.empty { Button("Add sample workouts") { run { try await gym.api.addSample(); await again("Sample workouts added") } } }
                } header: {
                    Text("Your data")
                } footer: {
                    foot("\(plural(me.logged.workouts, "workout")) and \(plural(me.logged.sets, "set")) logged. Exports are CSV files, which open in Numbers or Excel.")
                }
                .disabled(working).listRowBackground(Theme.card)
                Section {
                    TextField("Type \(me.username) to confirm", text: $typed).textInputAutocapitalization(.never).autocorrectionDisabled()
                    Button("Delete account", role: .destructive) { deleting = true }.disabled(working || typed.lowercased() != me.username.lowercased())
                } header: {
                    Text("Delete account")
                } footer: {
                    foot("Deletes your account and every workout in it, and stops all sharing. This can't be undone, so export your data first if you want to keep it.")
                }
                .listRowBackground(Theme.card)
            } else {
                Waiting(problem: problem) { await load() }.listRowBackground(Color.clear)
            }
            if let problem, me != nil { Text(problem).font(.spot(16, .bold)).foregroundStyle(Theme.flame).listRowBackground(Color.clear) }
        }
        .font(.spot(17))
        .scrollContentBackground(.hidden)
        .screen()
        .navigationTitle("Account").navigationBarTitleDisplayMode(.inline)
        .task { await load() }
        .sheet(item: $file) { ShareSheet(items: [$0.url]).presentationDetents([.medium, .large]) }
        .confirmationDialog("Sign out everywhere else?", isPresented: $signingOut, titleVisibility: .visible) {
            Button("Sign out everywhere else") { run { try await gym.api.signOutEverywhereElse(); gym.say("Signed out everywhere else") } }
        }
        .confirmationDialog("Remove the sample workouts?", isPresented: $removing, titleVisibility: .visible) {
            Button("Remove them", role: .destructive) { run { try await gym.api.removeSample(); await again("Sample workouts removed") } }
        } message: {
            Text("Anything you've logged yourself stays.")
        }
        .confirmationDialog("Delete your account?", isPresented: $deleting, titleVisibility: .visible) {
            Button("Delete account", role: .destructive) { run { try await gym.api.deleteAccount(typed); await gym.signOut() } }
        } message: {
            Text("Everything in it goes, and it can't be undone.")
        }
    }

    private func foot(_ words: String) -> some View { Text(words).font(.spot(13, relativeTo: .footnote)) }

    private func load() async {
        problem = nil
        do {
            let fresh = try await gym.api.me()
            if username.isEmpty { username = fresh.username }
            me = fresh
        } catch {
            if me == nil { problem = error.localizedDescription }
        }
    }

    private func take(_ fresh: Me, _ words: String) {
        me = fresh
        username = fresh.username
        changed(fresh)
        gym.say(words)
        Task { await gym.refresh() }
    }

    private func again(_ words: String) async {
        gym.say(words)
        await gym.changedLog()
        await load()
    }

    private func run(_ change: @escaping () async throws -> Void) {
        working = true
        problem = nil
        Task {
            defer { working = false }
            do { try await change() } catch { problem = error.localizedDescription }
        }
    }

    private func export(_ what: String) {
        run {
            let data = try await gym.api.bytes("GET", "/export/\(what).csv")
            let url = URL.temporaryDirectory.appending(path: "spot-me-bro-\(what).csv")
            try data.write(to: url)
            file = Exported(url: url)
        }
    }
}
