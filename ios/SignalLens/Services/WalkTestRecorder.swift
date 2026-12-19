import Combine
import CoreLocation
import Foundation

/// Foreground only. No uploads. Stored outside iCloud backup under iOS Data Protection.
@MainActor
final class WalkTestRecorder: ObservableObject {
  @Published private(set) var isRecording = false
  @Published private(set) var isPaused = false
  @Published private(set) var samples: [FieldNote] = []
  @Published private(set) var walkId = UUID().uuidString.lowercased()
  @Published var message: String?
  private var timer: Timer?
  private let file: URL
  private var loadFailed = false

  init() {
    let root = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
    file = root.appendingPathComponent("SignalLensNotes-v2.json")
    guard FileManager.default.fileExists(atPath: file.path) else { return }
    do { samples = try JSONDecoder().decode([FieldNote].self, from: Data(contentsOf: file)) } catch
    {
      loadFailed = true
      message = "Saved notes could not be read. They have not been overwritten."
    }
  }
  private func persist(_ next: [FieldNote]) throws {
    guard !loadFailed || next.isEmpty else { throw CocoaError(.fileReadCorruptFile) }
    if next.isEmpty {
      if FileManager.default.fileExists(atPath: file.path) {
        try FileManager.default.removeItem(at: file)
      }
      loadFailed = false
      samples = []
      return
    }
    guard next.count <= FieldNote.maxNotes else { throw NotebookError.notebookFull }
    let dir = file.deletingLastPathComponent()
    try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    try JSONEncoder().encode(next).write(to: file, options: [.atomic, .completeFileProtection])
    var url = file
    var attributes = URLResourceValues()
    attributes.isExcludedFromBackup = true
    try url.setResourceValues(attributes)
    samples = next
  }
  func clear() {
    stop()
    do {
      try persist([])
      message = "Local notebook cleared."
    } catch { message = error.localizedDescription }
  }
  func start(location: LocationManager, proxy: SignalProxyMonitor) {
    guard !isRecording else { return }
    if !isPaused { walkId = UUID().uuidString.lowercased() }
    isPaused = false
    isRecording = true
    message = nil
    location.start()
    func capture() {
      guard self.isRecording else { return }
      guard let l = location.recent else {
        self.message = "Waiting for a recent foreground location. No sample recorded."
        return
      }
      let p = proxy.recent
      let row = FieldNote(
        id: UUID(), timestamp: Date(), walkId: self.walkId, kind: .walk,
        latitude: l.coordinate.latitude, longitude: l.coordinate.longitude,
        horizontalAccuracyM: l.horizontalAccuracy,
        proxyScore: p?.score, latencyMs: p?.latency, throughputMbps: p?.throughput,
        manualRsrpDbm: nil, predictedDbm: nil, context: "")
      do {
        try self.persist(self.samples + [row])
        self.message = nil
      } catch {
        self.stop()
        self.message = error.localizedDescription
        location.stop()
      }
    }
    capture()
    timer = Timer.scheduledTimer(withTimeInterval: 10, repeats: true) { _ in
      Task { @MainActor in capture() }
    }
  }
  func stop() {
    timer?.invalidate()
    timer = nil
    isRecording = false
    isPaused = false
  }
  func pauseForBackground() {
    guard isRecording else { return }
    timer?.invalidate()
    timer = nil
    isRecording = false
    isPaused = true
    message =
      "Walk paused outside the app. Resume to keep the same walk ID; no background locations were logged."
  }
  func saveManual(
    rsrp: Double, location: CLLocation?, prediction: Double?, context: String,
    studyCohort: String? = nil
  ) throws {
    guard rsrp.isFinite, (-160 ... -20).contains(rsrp) else { throw NotebookError.invalidEntry }
    var row = FieldNote(
      id: UUID(), timestamp: Date(), walkId: walkId, kind: .manual,
      latitude: location?.coordinate.latitude, longitude: location?.coordinate.longitude,
      horizontalAccuracyM: location?.horizontalAccuracy,
      proxyScore: nil, latencyMs: nil, throughputMbps: nil, manualRsrpDbm: rsrp,
      predictedDbm: prediction, context: String(context.prefix(160)))
    if let cohort = studyCohort, isRecording, FieldNote.validStudyKey(cohort),
      prediction?.isFinite == true
    {
      row.studyCohort = cohort
    }
    try persist(samples + [row])
    message = nil
  }
}
