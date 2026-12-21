import SwiftUI
import UniformTypeIdentifiers

struct CSVDocument: FileDocument {
  static let readableContentTypes: [UTType] = [.commaSeparatedText]
  let contents: Data
  init(_ value: String) { contents = Data(value.utf8) }
  init(configuration: ReadConfiguration) throws {
    contents = configuration.file.regularFileContents ?? Data()
  }
  func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
    FileWrapper(regularFileWithContents: contents)
  }
}
struct WalkTestView: View {
  @EnvironmentObject private var recorder: WalkTestRecorder
  @EnvironmentObject private var proxy: SignalProxyMonitor
  @EnvironmentObject private var location: LocationManager
  @State private var export = false
  @State private var clear = false
  @State private var exact = false
  @State private var studyExport = false
  @State private var exportNote: String?
  var body: some View {
    NavigationStack {
      List {
        Section("Foreground walk") {
          Text(
            "Records one recent GPS fix every 10 seconds to this phone. It does not upload your route. Leaving the app pauses recording. Resume after reading Field Test to keep the same walk group."
          )
          LabeledContent(
            "Status",
            value: recorder.isRecording
              ? (location.recent == nil ? "Waiting for location" : "Recording")
              : (recorder.isPaused ? "Paused" : "Not recording"))
          if recorder.isRecording || recorder.isPaused {
            LabeledContent("Walk ID", value: String(recorder.walkId.prefix(8)))
          }
          LabeledContent("Saved entries", value: "\(recorder.samples.count)")
          Button(
            recorder.isRecording
              ? "Finish walk" : recorder.isPaused ? "Resume this walk" : "Start local walk with GPS"
          ) {
            if recorder.isRecording {
              recorder.stop()
              location.stop()
            } else {
              recorder.start(location: location, proxy: proxy)
            }
          }.buttonStyle(.borderedProminent)
          if recorder.isPaused {
            Button("Finish paused walk") {
              recorder.stop()
              location.stop()
            }
          }
          if let msg = recorder.message { Text(msg).font(.footnote) }
          if let msg = location.message { Text(msg).font(.footnote) }
        }
        Section("Optional connectivity probe") {
          Text(
            "One cellular TLS connection to Cloudflare downloads up to 256 KiB of test payload. It sends no GPS coordinates. A recent probe can annotate a walk sample; it cannot measure dBm."
          )
          if proxy.probing {
            ProgressView("Testing cellular connection…")
            Button("Cancel probe", role: .cancel) { proxy.stop() }
          } else {
            Button("Run one cellular probe") { proxy.probe() }
          }
          if let p = proxy.last {
            LabeledContent("Time", value: p.at.formatted(date: .omitted, time: .shortened))
            LabeledContent(
              "TLS connection",
              value: p.latency.map { String(format: "%.0f ms", $0) } ?? "Unavailable")
            LabeledContent(
              "Transfer rate",
              value: p.throughput.map { String(format: "%.1f Mbps", $0) } ?? "Unavailable")
            LabeledContent(
              "Connectivity score (not dBm)",
              value: p.score.map { String(format: "%.0f / 100", $0) } ?? "Unavailable")
          }
          if let msg = proxy.message { Text(msg).font(.footnote) }
        }
        if recorder.samples.isEmpty {
          Section("Notebook") {
            Text("No saved entries. Record a walk here, or use Field note to save a reading without GPS.")
              .foregroundStyle(.secondary)
          }
        } else {
          Section("Notebook · newest first") {
            if recorder.samples.count > 20 {
              Text("Showing the latest 20 of \(recorder.samples.count) entries. The notebook CSV includes them all.")
                .font(.footnote).foregroundStyle(.secondary)
            }
            ForEach(Array(recorder.samples.suffix(20).reversed())) { s in
              VStack(alignment: .leading, spacing: 4) {
                Text(s.kind == .manual ? "Manual Field Test reading" : "Walk sample").font(
                  .headline)
                Text(s.timestamp.formatted()).font(.caption)
                if let x = s.manualRsrpDbm { Text(String(format: "Reported RSRP %.1f dBm", x)) }
                if let x = s.predictedDbm { Text(String(format: "Modeled power %.1f dBm", x)) }
                if let x = s.proxyScore { Text(String(format: "Connectivity proxy %.0f/100", x)) }
                if !s.context.isEmpty { Text(s.context).font(.caption) }
              }.accessibilityElement(children: .combine)
            }
          }
          Section("Export") {
            Toggle("Include precise GPS and timestamps", isOn: $exact)
            Text(
              exact
                ? "This CSV can identify where and when you walked. Only save it somewhere you control."
                : "Default CSV leaves out coordinates, timestamps and personal notes. Walk groups are retained."
            )
            .font(.footnote)
            Button("Save notebook CSV…") {
              studyExport = false
              export = true
            }
            let pairs = recorder.samples.filter { $0.isStudyPair }
            if !pairs.isEmpty {
              Button("Save paired study CSV (\(pairs.count))…") {
                studyExport = true
                export = true
              }
              Text(
                "Reviewed pairs only. Always excludes coordinates, timestamps and notes; compare at least two independent walks from one cohort."
              ).font(.footnote)
            }
            if let exportNote { Text(exportNote).font(.footnote) }
          }
        }
        if !recorder.samples.isEmpty || recorder.message != nil {
          Section { Button("Delete local notebook", role: .destructive) { clear = true } }
        }
      }.navigationTitle("Walk notebook")
        .fileExporter(
          isPresented: $export,
          document: CSVDocument(
            studyExport
              ? FieldNote.studyCSV(recorder.samples)
              : FieldNote.csv(recorder.samples, includeLocations: exact)),
          contentType: .commaSeparatedText,
          defaultFilename: studyExport ? "signal-lens-paired-study" : "signal-lens-field-notes"
        ) { outcome in
          switch outcome {
          case .success: exportNote = "Export saved."
          case .failure(let e): exportNote = e.localizedDescription
          }
          exact = false
        }
        .confirmationDialog(
          "Delete the notes stored on this iPhone? Exported copies are not affected.",
          isPresented: $clear
        ) {
          Button("Delete notebook", role: .destructive) {
            recorder.clear()
            location.stop()
          }
        }
    }
  }
}
