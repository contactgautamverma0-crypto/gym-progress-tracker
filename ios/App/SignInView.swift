import AuthenticationServices
import SwiftUI

struct SignInView: View {
    @Environment(Gym.self) private var gym
    @Environment(\.webAuthenticationSession) private var browser
    @State private var working = false
    @State private var problem: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 18) {
            Spacer()
            Image("Word").resizable().scaledToFit().frame(width: 230).accessibilityLabel("Spot Me Bro")
            Text("Log your sets.\nBeat your last one.")
                .font(.spot(38, .black, relativeTo: .largeTitle)).tracking(-1)
                .foregroundStyle(Theme.text)
                .fixedSize(horizontal: false, vertical: true)
            Text("Your plan, records and streak from the website, on your iPhone and Apple Watch.")
                .font(.spot(17)).foregroundStyle(Theme.quiet)
            if let problem {
                Text(problem).font(.spot(15, .bold)).foregroundStyle(Theme.flame)
            }
            Button(action: signIn) {
                if working { ProgressView().tint(Theme.onLime) } else { Text("Sign in") }
            }
            .buttonStyle(BigButton())
            .disabled(working)
            .padding(.top, 6)
            Text("New here? Sign in makes your account too. By using the app you agree to the [terms](https://gautamverma.pythonanywhere.com/terms) and [privacy policy](https://gautamverma.pythonanywhere.com/privacy).")
                .font(.spot(13, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
        }
        .padding(24)
        .frame(maxWidth: 520)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background {
            ZStack {
                Theme.background
                GeometryReader { space in
                    Image("Rack").resizable().scaledToFill()
                        .frame(width: space.size.width, height: space.size.height * 0.62).clipped()
                }
                LinearGradient(
                    colors: [Theme.background.opacity(0.1), Theme.background.opacity(0.55), Theme.background, Theme.background],
                    startPoint: .top, endPoint: .bottom)
            }
            .ignoresSafeArea()
            .accessibilityHidden(true)
        }
    }

    private func signIn() {
        working = true
        problem = nil
        Task {
            defer { working = false }
            let attempt = SignIn()
            do {
                let back = try await browser.authenticate(using: attempt.page(gym.server), callbackURLScheme: SignIn.scheme)
                gym.signIn(try await attempt.finish(back, server: gym.server, device: UIDevice.current.name))
            } catch let error as ASWebAuthenticationSessionError where error.code == .canceledLogin {
                return
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}
