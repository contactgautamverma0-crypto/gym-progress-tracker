import SwiftUI

/// How to do an exercise: the start and finish, three steps, a tip and what it trains.
struct GuideView: View {
    @Environment(Gym.self) private var gym
    var name: String
    @State private var guide: Guide?
    @State private var problem: String?

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                if let guide {
                    MovingPictures(pictures: guide.pictures, name: guide.name)
                    VStack(alignment: .leading, spacing: 5) {
                        Text("\(guide.group) · \(guide.equipment)").font(.spot(15, .bold, relativeTo: .subheadline)).foregroundStyle(Theme.lime)
                        Text(guide.name).font(.spot(30, .black, relativeTo: .title)).tracking(-0.7).foregroundStyle(Theme.text)
                        Text(guide.summary).font(.spot(17)).foregroundStyle(Theme.quiet)
                    }
                    SectionTitle(words: "How to do it")
                    ForEach(Array(guide.steps.enumerated()), id: \.offset) { at, step in
                        HStack(alignment: .top, spacing: 13) {
                            Text("\(at + 1)").font(.spot(16, .black)).foregroundStyle(Theme.onLime)
                                .frame(width: 30, height: 30).background(Theme.lime, in: .circle)
                            Text(step).font(.spot(17)).foregroundStyle(Theme.text).padding(.top, 4)
                        }
                        .accessibilityElement(children: .combine)
                    }
                    Card {
                        Label { Text(guide.tip).font(.spot(17)).foregroundStyle(Theme.text) } icon: {
                            Image(systemName: "lightbulb.fill").foregroundStyle(Theme.lime)
                        }
                    }
                    SectionTitle(words: "Muscles")
                    Text(muscles(guide)).font(.spot(17)).foregroundStyle(Theme.text)
                    Text("Pictures: [Exercise data by RepDB (repdb.co)](https://repdb.co)").font(.spot(13, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                } else if let problem {
                    Text(problem).font(.spot(17)).foregroundStyle(Theme.quiet).padding(.top, 40)
                } else {
                    ProgressView().frame(maxWidth: .infinity).padding(.top, 80)
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationBarTitleDisplayMode(.inline)
        .task {
            do { guide = try await gym.api.guide(name) } catch { problem = error.localizedDescription }
        }
    }

    private func muscles(_ guide: Guide) -> String {
        "Mainly \(guide.mainly.map { $0.lowercased() }.formatted(.list(type: .and)))."
            + (guide.also.isEmpty ? "" : " Also \(guide.also.map { $0.lowercased() }.formatted(.list(type: .and))).")
    }
}

/// Goes between the start and the finish, so you see the movement. Side by side for people who've asked for less motion.
struct MovingPictures: View {
    @Environment(Gym.self) private var gym
    @Environment(\.accessibilityReduceMotion) private var still
    var pictures: [Guide.Picture]
    var name: String

    var body: some View {
        if still {
            HStack { ForEach(pictures) { frame($0) } }
        } else {
            TimelineView(.periodic(from: .now, by: 1.4)) { time in
                let shown = Int(time.date.timeIntervalSinceReferenceDate / 1.4) % max(1, pictures.count)
                ZStack {
                    ForEach(Array(pictures.enumerated()), id: \.offset) { at, picture in
                        frame(picture).opacity(at == shown ? 1 : 0)
                    }
                }
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("\(name), from start to finish")
        }
    }

    private func frame(_ picture: Guide.Picture) -> some View {
        AsyncImage(url: gym.api.picture(picture.url)) { image in
            image.resizable().scaledToFit()
        } placeholder: {
            Theme.card.aspectRatio(1, contentMode: .fit)
        }
        .overlay(alignment: .bottomLeading) {
            Text(picture.label).font(.spot(14, .bold, relativeTo: .footnote)).foregroundStyle(Theme.text)
                .padding(.horizontal, 12).padding(.vertical, 6).background(Theme.background.opacity(0.82), in: .capsule).padding(12)
        }
        .clipShape(.rect(cornerRadius: 24))
        .accessibilityLabel("\(name): \(picture.label.lowercased())")
    }
}
