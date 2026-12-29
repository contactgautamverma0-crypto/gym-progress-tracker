import Charts
import SwiftUI

struct LiftsView: View {
    @Environment(Gym.self) private var gym

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 10) {
                    if let lifts = gym.lifts {
                        if lifts.isEmpty {
                            ContentUnavailableView("Nothing to chart yet", systemImage: "chart.line.uptrend.xyaxis", description: Text("Log a set and your progress shows up here."))
                                .padding(.top, 80)
                        }
                        ForEach(lifts) { lift in
                            NavigationLink(value: lift) { row(lift) }.buttonStyle(.plain)
                        }
                    } else {
                        ProgressView().padding(.top, 120)
                    }
                }
                .padding(.horizontal, 16).padding(.bottom, 24).column()
            }
            .refreshable { await gym.loadLifts() }
            .screen()
            .navigationTitle("Progress")
            .navigationDestination(for: Lift.self) { LiftView(lift: $0) }
            .task { await gym.loadLifts() }
        }
    }

    private func row(_ lift: Lift) -> some View {
        Card(padding: 13) {
            HStack(spacing: 13) {
                LiftPicture(path: lift.picture)
                VStack(alignment: .leading, spacing: 2) {
                    Text(lift.name).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                    Text("Est. max \(lift.best.plain) kg").font(.spot(15, relativeTo: .subheadline)).foregroundStyle(Theme.quiet)
                }
                Spacer(minLength: 6)
                if lift.points.count > 1 {
                    Chart(lift.points) {
                        LineMark(x: .value("Day", $0.date), y: .value("Max", $0.max)).foregroundStyle(Theme.lime).lineStyle(.init(lineWidth: 2.5, lineCap: .round))
                    }
                    .chartXAxis(.hidden).chartYAxis(.hidden).chartYScale(domain: .automatic(includesZero: false))
                    .frame(width: 74, height: 34).accessibilityHidden(true)
                }
            }
        }
        .contentShape(.rect)
    }
}

struct LiftView: View {
    var lift: Lift
    @State private var picked: Date?

    private var shown: Lift.Point? {
        guard let picked else { return nil }
        return lift.points.min { abs($0.date.timeIntervalSince(picked)) < abs($1.date.timeIntervalSince(picked)) }
    }

    var body: some View {
        ScrollView {
            VStack(spacing: 12) {
                Card {
                    HStack {
                        Stat(value: "\(lift.best.plain) kg", label: "best est. max")
                        Stat(value: setText(lift.heaviest.weight, lift.heaviest.reps), label: "heaviest set")
                    }
                }
                Card {
                    VStack(alignment: .leading, spacing: 12) {
                        VStack(alignment: .leading, spacing: 1) {
                            Text(shown.map { "\($0.max.plain) kg" } ?? "Estimated max").font(.spot(19, .black)).foregroundStyle(Theme.text)
                            Text(shown.map { "\(Day.words($0.day)), \(setText($0.weight, $0.reps))" } ?? "From your best set each workout. Touch the chart for a day.")
                                .font(.spot(14, relativeTo: .footnote)).foregroundStyle(Theme.quiet)
                        }
                        chart
                    }
                }
                let records = lift.points.filter(\.record).reversed()
                if !records.isEmpty {
                    SectionTitle(words: "Records").padding(.top, 8)
                    ForEach(Array(records.prefix(8))) { point in
                        Card(padding: 14) {
                            HStack {
                                Image(systemName: "trophy.fill").foregroundStyle(Theme.lime)
                                Text(setText(point.weight, point.reps)).font(.spot(17, .bold)).foregroundStyle(Theme.text)
                                Spacer()
                                Text(Day.words(point.day)).font(.spot(15)).foregroundStyle(Theme.quiet)
                            }
                        }
                        .accessibilityElement(children: .combine)
                    }
                }
            }
            .padding(16).column()
        }
        .screen()
        .navigationTitle(lift.name)
        .navigationBarTitleDisplayMode(.inline)
    }

    private var chart: some View {
        Chart {
            ForEach(lift.points) { point in
                LineMark(x: .value("Day", point.date), y: .value("Estimated max", point.max))
                    .foregroundStyle(Theme.lime).lineStyle(.init(lineWidth: 2.5, lineCap: .round, lineJoin: .round))
                if point.record || lift.points.count == 1 {
                    PointMark(x: .value("Day", point.date), y: .value("Estimated max", point.max)).foregroundStyle(Theme.lime).symbolSize(55)
                }
            }
            if let shown {
                RuleMark(x: .value("Day", shown.date)).foregroundStyle(Theme.line)
                PointMark(x: .value("Day", shown.date), y: .value("Estimated max", shown.max)).foregroundStyle(Theme.text).symbolSize(90)
            }
        }
        .chartXSelection(value: $picked)
        .chartXScale(range: .plotDimension(startPadding: 6, endPadding: 22))
        .chartYScale(domain: .automatic(includesZero: false))
        .chartYAxis {
            AxisMarks(position: .leading, values: .automatic(desiredCount: 4)) {
                AxisGridLine().foregroundStyle(Theme.line.opacity(0.4))
                AxisValueLabel().foregroundStyle(Theme.quiet)
            }
        }
        .chartXAxis {
            AxisMarks(values: .automatic(desiredCount: 4)) { AxisValueLabel(format: .dateTime.day().month(.abbreviated)).foregroundStyle(Theme.quiet) }
        }
        .frame(height: 230)
    }
}
