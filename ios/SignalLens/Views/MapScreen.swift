import MapKit
import SwiftUI

struct MapScreen: View {
  @EnvironmentObject private var location: LocationManager
  @EnvironmentObject private var notebook: WalkTestRecorder
  @State private var enabled = false
  private static let defaultRegion = MKCoordinateRegion(
    center: .init(latitude: 33.1032, longitude: -96.6706),
    span: .init(latitudeDelta: 0.035, longitudeDelta: 0.035))
  @State private var position: MapCameraPosition = .region(Self.defaultRegion)
  @State private var center = Self.defaultRegion.center
  @State private var receiver: CLLocationCoordinate2D?
  @State private var towers: [Tower] = []
  @State private var prediction: Prediction?
  @State private var message: String?
  @State private var busy = false
  @State private var operation = UUID()
  var body: some View {
    NavigationStack {
      if !enabled {
        ScrollView {
          VStack(alignment: .leading, spacing: 18) {
            Label("Optional regional map", systemImage: "map").font(
              .caption.monospaced().bold())
            Text("Investigate a place").font(.largeTitle.bold())
            Text(
              "Apple Maps loads map tiles. Predicting a selected point sends its precise coordinates to your configured backend. No measurements or walks are uploaded."
            )
            LabeledContent(
              "Your backend",
              value: APIClient.validated(APIClient.configured)?.host ?? "Invalid URL")
            Text(
              "The default Allen, Texas camera is a starting view, not a claim of data coverage. Without a populated backend, use the offline Atlas."
            ).foregroundStyle(.secondary)
            Button("Open live map") { enabled = true }.buttonStyle(.borderedProminent)
          }.padding()
        }
      } else {
        GeometryReader { bounds in
          ScrollView {
            VStack(alignment: .leading, spacing: 12) {
              MapReader { proxy in
                Map(position: $position) {
                  ForEach(towers) { t in
                    Marker(
                      "Candidate \(t.radio)", systemImage: "antenna.radiowaves.left.and.right",
                      coordinate: .init(latitude: t.lat, longitude: t.lon)
                    ).tint(.teal)
                  }
                  if let r = receiver { Marker("Selected receiver", coordinate: r).tint(.orange) }
                  if let p = prediction, let r = receiver, let a = p.towerLat, let b = p.towerLon {
                    MapPolyline(coordinates: [r, .init(latitude: a, longitude: b)]).stroke(
                      .teal, style: StrokeStyle(lineWidth: 3, dash: [5, 3]))
                  }
                }.onMapCameraChange { center = $0.region.center }
                  .onTapGesture { point in
                    if let c = proxy.convert(point, from: .local) { choose(c) }
                  }.accessibilityLabel("Live map. Pan the map, then use Select map center.")
              }
              .frame(height: max(240, bounds.size.height * 0.48))
              ViewThatFits(in: .horizontal) {
                HStack { mapActions }
                VStack(alignment: .leading) { mapActions }
              }.buttonStyle(.bordered).padding(.horizontal)
              if receiver == nil {
                Text("Tap the map or select its center. Predict sends the selected point to your backend.")
                  .font(.footnote).foregroundStyle(.secondary).padding(.horizontal)
              }
              if let locationMessage = location.message {
                Text(locationMessage).font(.caption).padding(.horizontal)
              }
              if let r = receiver {
                Button {
                  request(r)
                } label: {
                  Label("Predict selected point", systemImage: "arrow.up.right")
                }
                .buttonStyle(.borderedProminent).padding(.horizontal).disabled(busy)
                Text(
                  "Sends coordinates to \(APIClient.validated(APIClient.configured)?.host ?? "invalid backend")."
                ).font(.caption).padding(.horizontal)
              }
              if busy { ProgressView("Checking candidate path…").padding(.horizontal) }
              if let msg = message { Text(msg).font(.footnote).padding(.horizontal) }
              if let p = prediction {
                PredictionCard(prediction: p) { self.prediction = nil }
              }
            }.padding(.bottom)
          }
        }.navigationTitle("Live map").navigationBarTitleDisplayMode(.inline)
          .toolbar {
            Button("Close") {
              enabled = false
              choose(nil)
              if !notebook.isRecording { location.stop() }
            }
          }
      }
    }.onDisappear { if !notebook.isRecording { location.stop() } }
  }

  @ViewBuilder private var mapActions: some View {
    Button("Select map center") { choose(center) }
    Button("Use GPS") {
      if let l = location.recent {
        choose(l.coordinate)
        position = .region(
          .init(
            center: l.coordinate, span: .init(latitudeDelta: 0.01, longitudeDelta: 0.01)))
      } else {
        location.start()
        message = "If a GPS fix becomes available, tap Use GPS again. You can always select the map center instead."
      }
    }
  }
  private func choose(_ point: CLLocationCoordinate2D?) {
    operation = UUID()
    receiver = point
    prediction = nil
    towers = []
    message = nil
    busy = false
  }
  private func request(_ r: CLLocationCoordinate2D) {
    let id = UUID()
    operation = id
    busy = true
    message = nil
    prediction = nil
    towers = []
    Task {
      defer { if operation == id { busy = false } }
      do {
        let p = try await APIClient.predict(lat: r.latitude, lon: r.longitude)
        guard operation == id else { return }
        prediction = p
        if let t = try? await APIClient.towers(lat: r.latitude, lon: r.longitude), operation == id {
          towers = t
        }
      } catch {
        if operation == id {
          message = error.localizedDescription + " The synthetic Atlas is still available."
        }
      }
    }
  }
}
