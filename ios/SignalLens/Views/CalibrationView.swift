import CoreLocation
import SwiftUI

struct CalibrationView: View {
  @EnvironmentObject private var recorder: WalkTestRecorder
  @EnvironmentObject private var location: LocationManager
  @State private var text = ""
  @State private var context = ""
  @State private var result = ""
  @State private var cohort = ""
  @State private var attach = false
  @State private var busy = false
  @State private var confirmed = false
  @State private var snapshot: Snapshot?
  @State private var pending = UUID()
  private enum Input: Hashable { case reading, note, cohort }
  @FocusState private var input: Input?
  private struct Snapshot { let position: CLLocation, model: Prediction, fetched: Date }
  var body: some View {
    NavigationStack {
      Form {
        Section("Manual observation") {
          Text(
            "Read the serving-cell RSRP from Field Test Mode on a supported iPhone, then transcribe it here. If you cannot identify RSRP, do not use bars or throughput instead."
          )
          VStack(alignment: .leading, spacing: 6) {
            Text("Serving-cell RSRP (dBm)").font(.subheadline.bold())
            TextField("Example: −98", text: $text)
              .keyboardType(.numbersAndPunctuation).focused($input, equals: .reading)
              .accessibilityLabel("Serving-cell RSRP in dBm")
              .accessibilityIdentifier("note.rsrp")
          }
          VStack(alignment: .leading, spacing: 6) {
            Text("Personal note (optional)").font(.subheadline.bold())
            TextField("Device or conditions", text: $context, axis: .vertical)
              .focused($input, equals: .note).accessibilityLabel("Personal note")
            Text("Stays on this phone; never included in exports.")
              .font(.footnote).foregroundStyle(.secondary)
          }
          if !text.isEmpty && parsed == nil {
            Text("Use a number from −160 to −20 dBm.").font(.footnote)
          }
        }
        Section("Optional GPS and model snapshot") {
          Toggle("Attach GPS to this local entry", isOn: $attach)
            .onChange(of: attach) { _, on in
              invalidateRequest()
              if on { location.start() } else if !recorder.isRecording { location.stop() }
            }
          if attach {
            if let l = location.recent {
              LabeledContent("GPS accuracy", value: String(format: "±%.0f m", l.horizontalAccuracy))
            } else {
              Text(location.message ?? "Waiting for a recent location…").font(.footnote)
            }
            Button(busy ? "Fetching…" : "Fetch model at this location") { fetch() }
              .disabled(location.recent == nil || busy)
            Text(
              "Fetch sends these coordinates, not your reading or note, to \(APIClient.validated(APIClient.configured)?.host ?? "invalid backend")."
            ).font(.footnote)
          }
          if let s = snapshot {
            LabeledContent("Modeled received power", value: AtlasScreen.power(s.model.predictedDbm))
            LabeledContent("Candidate cell", value: s.model.towerId ?? "Unknown")
            LabeledContent("Model", value: s.model.modelVersion ?? "Unknown")
            Text("Stay at the sampled position. A model snapshot can be attached for 60 seconds.")
              .font(.footnote)
          }
        }
        if recorder.isRecording, let s = snapshot, s.model.predictedDbm != nil,
          s.model.towerId != nil, s.model.modelVersion != nil
        {
          Section("Optional: include in a paired study") {
            Text(
              "Use only if you can check the reported serving cell against this candidate and verify the same device, carrier, radio/band, metric and model assumptions across walks. If not, leave this off."
            )
            Toggle("I verified cell, timing and comparable radio conditions", isOn: $confirmed)
            if confirmed {
              TextField("Anonymous cohort alias, e.g. PilotA", text: $cohort)
                .focused($input, equals: .cohort)
                .accessibilityLabel("Anonymous cohort alias")
                .textInputAutocapitalization(.never).autocorrectionDisabled()
              Text(
                "Use the same alias only for comparable readings. Start with a letter; use letters, digits, . _ or -. Model version is appended. Do not enter identifying information."
              ).font(.footnote)
            }
            Text(
              "Received power ≠ RSRP. This pair describes an exploratory empirical relationship, not RF accuracy."
            ).font(.footnote)
          }
        }
        Section {
          Button("Save manual field note") { save() }
            .disabled(
              parsed == nil || busy || (attach && location.recent == nil)
                || (confirmed && studyKey == nil))
          if !result.isEmpty { Text(result).font(.subheadline) }
          Text(
            "Saved locally in Walk. An unpaired reading is still useful. No proxy calibration or model training runs on the phone."
          ).font(.footnote).foregroundStyle(.secondary)
        }
      }.navigationTitle("Field note")
        .scrollDismissesKeyboard(.interactively)
        .toolbar {
          ToolbarItemGroup(placement: .keyboard) {
            Spacer()
            Button("Done") { input = nil }
          }
        }
        .onDisappear {
          invalidateRequest()
          if !recorder.isRecording { location.stop() }
          attach = false
        }
    }
  }
  private var parsed: Double? { FieldNote.rsrp(text.replacingOccurrences(of: "−", with: "-")) }
  private var studyKey: String? {
    guard confirmed, let alias = FieldNote.cohortAlias(cohort),
      let version = snapshot?.model.modelVersion
    else { return nil }
    return FieldNote.studyKey(alias: alias, modelVersion: version)
  }
  private func invalidateRequest() {
    pending = UUID()
    snapshot = nil
    confirmed = false
    busy = false
  }
  private func fetch() {
    guard let l = location.recent else { return }
    invalidateRequest()
    let ticket = pending
    busy = true
    result = ""
    Task {
      defer { if pending == ticket { busy = false } }
      do {
        let p = try await APIClient.predict(lat: l.coordinate.latitude, lon: l.coordinate.longitude)
        guard pending == ticket else { return }
        guard p.status == "modeled", p.predictedDbm != nil else {
          result = "No complete model estimate. You can save a manual note without a pair."
          return
        }
        snapshot = Snapshot(position: l, model: p, fetched: Date())
        result = ""
      } catch {
        if pending == ticket {
          result = error.localizedDescription + " You can still save an unpaired observation."
        }
      }
    }
  }
  private func save() {
    guard let rsrp = parsed else { return }
    let fix = attach ? location.recent : nil
    guard !attach || fix != nil else {
      result = "No recent GPS fix. Turn off GPS attachment or try again."
      return
    }
    var predicted: Double?
    var key: String?
    if let s = snapshot {
      guard s.position.horizontalAccuracy <= 25 || !confirmed else {
        invalidateRequest()
        result = "GPS uncertainty exceeds 25 m. Record an unpaired note instead."
        return
      }
      guard Date().timeIntervalSince(s.fetched) <= 60,
        abs(s.position.timestamp.timeIntervalSinceNow) <= 90,
        let fix, !confirmed || fix.horizontalAccuracy <= 25, fix.distance(from: s.position) <= 15
      else {
        invalidateRequest()
        result = "Location changed or snapshot expired. Fetch again, or save without a pair."
        return
      }
      predicted = s.model.predictedDbm
      if confirmed {
        guard recorder.isRecording, let valid = studyKey else {
          result = "Enter a valid cohort alias during a foreground walk."
          return
        }
        key = valid
      }
    }
    do {
      try recorder.saveManual(
        rsrp: rsrp, location: snapshot?.position ?? fix, prediction: predicted, context: context,
        studyCohort: key)
      result =
        key == nil
        ? "Saved to this phone; not included in the paired study."
        : "Validated pair saved to this walk. Export it from Walk."
      invalidateRequest()
      input = nil
      text = ""
      context = ""
    } catch { result = error.localizedDescription }
  }
}
