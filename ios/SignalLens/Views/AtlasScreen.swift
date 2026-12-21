import SwiftUI

struct AtlasScreen: View {
  @State private var atlas: DemoAtlas?
  @State private var problem: String?
  @State private var selected = ""
  @State private var pinned: String?
  var body: some View {
    NavigationStack {
      ScrollView {
        VStack(alignment: .leading, spacing: 18) {
          Text("Meridian Ward · Field atlas 01")
            .font(.caption.monospaced().bold()).foregroundStyle(.secondary)
          Text("Around the corner").font(.largeTitle.bold()).accessibilityAddTraits(.isHeader)
          Text(
            "Step behind the depot and compare the modeled signal with the open plaza. Both receivers point toward the same candidate tower."
          )
          Label("Fictional district · works offline", systemImage: "square.stack.3d.up")
            .font(.caption.bold())
          if let a = atlas, let v = a.scenario.landmarks.first(where: { $0.id == selected }),
            let s = a.sample(v.sampleId)
          {
            AtlasDiagram(atlas: a, selected: v, sample: s)
              .aspectRatio(1.55, contentMode: .fit)
              .clipShape(RoundedRectangle(cornerRadius: 18))
              .accessibilityElement(children: .ignore)
              .accessibilityAddTraits(.isImage)
              .accessibilityLabel(
                "Schematic of \(a.scenario.title). Receiver at \(v.name); candidate tower \(s.towerId ?? "unknown"); \(s.obstructionCount.map(String.init) ?? "unknown") modeled obstructions."
              )
            VStack(alignment: .leading, spacing: 8) {
              Text("Receiver").font(.caption.bold()).foregroundStyle(.secondary)
              Picker("Receiver", selection: $selected) {
                ForEach(a.scenario.landmarks) { l in Text(l.name).tag(l.id) }
              }.pickerStyle(.menu).accessibilityIdentifier("atlas.receiver")
              Text(Self.power(s.predictedDbm)).font(.largeTitle.monospacedDigit().bold()).accessibilityIdentifier("atlas.power")
              Text("Estimated received power").font(.caption.bold())
              Text(
                s.predictedDbm == nil
                  ? "Required inputs are missing here. No complete estimate."
                  : "A modeled link budget, not measured RSRP or a guarantee of service."
              )
              .font(.subheadline).foregroundStyle(.secondary)
              Divider()
              row("Candidate tower", s.towerId ?? "Unavailable")
              row(
                "Path distance", s.towerDistanceM.map { String(format: "%.0f m", $0) } ?? "Unknown")
              row("Distance-only estimate", Self.power(s.baselineDbm))
              row("Building loss", Self.loss(s.obstructionPenaltyDb))
              row("Terrain loss", Self.loss(s.terrainPenaltyDb))
              if let low = s.sensitivityLowDbm, let high = s.sensitivityHighDbm {
                DisclosureGroup("Change the assumptions") {
                  Text(String(format: "%.1f to %.1f dBm", low, high)).monospacedDigit()
                  Text(
                    "What-if range from varying path-loss exponent and roof attenuation. It is not a confidence interval."
                  ).font(.footnote)
                }
              }
              if !s.obstructionIds.isEmpty {
                let names = s.obstructionIds.map { id in
                  a.scenario.buildings.first(where: { $0.id == id })?.name ?? id
                }
                Text("Path crosses: " + names.joined(separator: ", ")).font(.footnote)
              }
            }.fieldPlate()
            VStack(alignment: .leading, spacing: 10) {
              Text("Compare two positions").font(.headline).accessibilityAddTraits(.isHeader)
              if let pinned, let l = a.scenario.landmarks.first(where: { $0.id == pinned }),
                let p = a.sample(l.sampleId)
              {
                LabeledContent("Reference", value: l.name)
                Picker("Compare with", selection: $selected) {
                  ForEach(a.scenario.landmarks) { landmark in Text(landmark.name).tag(landmark.id) }
                }
                .pickerStyle(.menu)
                .accessibilityIdentifier("atlas.compareReceiver")
                if l.id == v.id {
                  Text("Choose a different receiver to see the change from your reference.")
                    .font(.subheadline).foregroundStyle(.secondary)
                } else if let b = s.predictedDbm, let base = p.predictedDbm {
                  Text(String(format: "%+.1f dB", b - base)).font(.title2.monospacedDigit().bold()).accessibilityIdentifier("atlas.delta")
                  if let d0 = p.baselineDbm, let d1 = s.baselineDbm,
                    let b0 = p.obstructionPenaltyDb, let b1 = s.obstructionPenaltyDb,
                    let t0 = p.terrainPenaltyDb, let t1 = s.terrainPenaltyDb
                  {
                    row("Distance contribution", String(format: "%+.1f dB", d1 - d0))
                    row("Building contribution", String(format: "%+.1f dB", b0 - b1))
                    row("Terrain contribution", String(format: "%+.1f dB", t0 - t1))
                  }
                  Text(
                    s.towerId == p.towerId
                      ? "Same candidate tower. Signed change in modeled power."
                      : "Candidate tower changed; do not attribute the whole change to a building."
                  ).font(.footnote)
                } else {
                  Text("Cannot compare: at least one power estimate is unknown.")
                }
                Button("Clear reference") { self.pinned = nil }
              } else {
                Text(
                  "Pin this receiver as your reference. Then choose the second position here."
                ).font(.subheadline)
              }
              if pinned != selected {
                Button(pinned == nil ? "Pin " + v.name : "Use " + v.name + " as reference") {
                  pinned = selected
                }.buttonStyle(.borderedProminent).accessibilityIdentifier("atlas.pin")
              }
            }.fieldPlate()
          } else if let problem {
            ContentUnavailableView(
              "Atlas unavailable", systemImage: "map", description: Text(problem))
          } else {
            ProgressView("Opening the bundled atlas…")
          }
        }.padding()
      }
      .background(Color(uiColor: .systemGroupedBackground))
      .navigationBarTitleDisplayMode(.inline)
      .task {
        guard atlas == nil else { return }
        do {
          guard let url = Bundle.main.url(forResource: "native-atlas", withExtension: "json") else {
            throw NotebookError.invalidAtlas
          }
          let parsed = try DemoAtlas.decode(Data(contentsOf: url))
          atlas = parsed
          selected = parsed.scenario.landmarks.first?.id ?? ""
          problem = nil
        } catch { problem = error.localizedDescription }
      }
    }
  }
  static func power(_ x: Double?) -> String {
    x.map { String(format: "%.1f dBm", $0) } ?? "Unavailable"
  }
  static func loss(_ x: Double?) -> String { x.map { String(format: "%.1f dB", $0) } ?? "Unknown" }
  private func row(_ title: String, _ value: String) -> some View {
    LabeledContent(title, value: value).font(.subheadline)
  }
}
extension View {
  func fieldPlate() -> some View {
    self.frame(maxWidth: .infinity, alignment: .leading).padding()
      .background(Color(uiColor: .secondarySystemGroupedBackground), in: RoundedRectangle(cornerRadius: 12))
  }
}
private struct AtlasDiagram: View {
  let atlas: DemoAtlas
  let selected: DemoAtlas.Landmark
  let sample: DemoAtlas.Sample
  let ink = Color(red: 0.14, green: 0.24, blue: 0.23)
  let teal = Color(red: 0.05, green: 0.38, blue: 0.34)
  let orange = Color(red: 0.65, green: 0.26, blue: 0.11)
  var body: some View {
    Canvas { ctx, size in
      ctx.fill(
        Path(CGRect(origin: .zero, size: size)),
        with: .color(Color(red: 0.95, green: 0.94, blue: 0.89)))
      let b = atlas.scenario.bounds
      let scale = min(
        (size.width - 24) / (b.maxXM - b.minXM), (size.height - 24) / (b.maxYM - b.minYM))
      func point(_ x: Double, _ y: Double) -> CGPoint {
        CGPoint(
          x: (size.width - (b.maxXM - b.minXM) * scale) / 2 + (x - b.minXM) * scale,
          y: (size.height - (b.maxYM - b.minYM) * scale) / 2 + (b.maxYM - y) * scale)
      }
      for building in atlas.scenario.buildings {
        let vertices = building.footprint.filter { $0.count == 2 }.map { point($0[0], $0[1]) }
        guard let first = vertices.first else { continue }
        var p = Path()
        p.move(to: first)
        for v in vertices.dropFirst() { p.addLine(to: v) }
        p.closeSubpath()
        let c = sample.obstructionIds.contains(building.id) ? orange : ink
        ctx.fill(p, with: .color(c.opacity(0.16)))
        ctx.stroke(p, with: .color(c), lineWidth: sample.obstructionIds.contains(building.id) ? 2.5 : 1)
      }
      let receiver = point(sample.xM, sample.yM)
      if let tower = atlas.scenario.towers.first(where: { $0.id == sample.towerId }) {
        let t = point(tower.xM, tower.yM)
        var p = Path()
        p.move(to: t)
        p.addLine(to: receiver)
        ctx.stroke(p, with: .color(teal), style: StrokeStyle(lineWidth: 2, dash: [4, 3]))
        var m = Path()
        m.move(to: CGPoint(x: t.x, y: t.y - 7))
        m.addLine(to: CGPoint(x: t.x - 6, y: t.y + 5))
        m.addLine(to: CGPoint(x: t.x + 6, y: t.y + 5))
        m.closeSubpath()
        ctx.fill(m, with: .color(ink))
      }
      for l in atlas.scenario.landmarks {
        let p = point(l.xM, l.yM)
        let r: CGFloat = l.id == selected.id ? 5 : 2.5
        ctx.fill(
          Path(ellipseIn: CGRect(x: p.x - r, y: p.y - r, width: r * 2, height: r * 2)),
          with: .color(l.id == selected.id ? orange : ink))
      }
    }
  }
}
