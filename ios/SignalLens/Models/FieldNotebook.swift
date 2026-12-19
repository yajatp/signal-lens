import Foundation

/// Receivers and geometry are generated once by the same offline model as the browser.
struct DemoAtlas: Decodable {
  let schemaVersion: Int
  let scenario: Scenario
  let samples: [Sample]
  struct Scenario: Decodable {
    let title: String
    let bounds: Bounds
    let towers: [Feature]
    let buildings: [Building]
    let landmarks: [Landmark]
  }
  struct Bounds: Decodable { let minXM, maxXM, minYM, maxYM: Double }
  struct Feature: Decodable, Identifiable {
    let id: String
    let xM, yM: Double
  }
  struct Building: Decodable, Identifiable {
    let id, name: String
    let footprint: [[Double]]
  }
  struct Landmark: Decodable, Identifiable {
    let id, name, sampleId: String
    let xM, yM: Double
  }
  struct Sample: Decodable, Identifiable {
    let id: String
    let xM, yM: Double
    let towerId: String?
    let towerDistanceM: Double?
    let obstructionCount: Int?
    let obstructionIds: [String]
    let baselineDbm, obstructionPenaltyDb, terrainPenaltyDb, predictedDbm: Double?
    let sensitivityLowDbm, sensitivityHighDbm: Double?
  }
  static func decode(_ data: Data) throws -> DemoAtlas {
    let decoder = JSONDecoder()
    decoder.keyDecodingStrategy = .convertFromSnakeCase
    let atlas = try decoder.decode(Self.self, from: data)
    guard atlas.schemaVersion == 1, !atlas.scenario.landmarks.isEmpty,
      atlas.scenario.bounds.maxXM > atlas.scenario.bounds.minXM,
      atlas.scenario.bounds.maxYM > atlas.scenario.bounds.minYM,
      atlas.scenario.landmarks.allSatisfy({ atlas.sample($0.sampleId) != nil })
    else { throw NotebookError.invalidAtlas }
    return atlas
  }
  func sample(_ id: String) -> Sample? { samples.first { $0.id == id } }
}

enum NotebookError: LocalizedError {
  case invalidAtlas, invalidEntry, notebookFull
  var errorDescription: String? {
    switch self {
    case .invalidAtlas:
      return
        "The bundled field atlas could not be read. Reinstall the app or regenerate the native atlas."
    case .invalidEntry: return "Enter a valid RSRP reading or a recent location before saving."
    case .notebookFull:
      return
        "Notebook limit reached. Export your entries, then clear the notebook before recording more."
    }
  }
}

struct FieldNote: Identifiable, Codable {
  enum Kind: String, Codable {
    case walk = "walk_sample"
    case manual = "manual_field_test"
  }
  let id: UUID, timestamp: Date
  let walkId: String, kind: Kind
  let latitude, longitude, horizontalAccuracyM: Double?
  let proxyScore, latencyMs, throughputMbps, manualRsrpDbm, predictedDbm: Double?
  let context: String
  var studyCohort: String? = nil
  static func cohortAlias(_ raw: String) -> String? {
    let trimmed = raw.trimmingCharacters(in: .whitespacesAndNewlines)
    let ascii = Set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-".utf8)
    guard (1...48).contains(trimmed.utf8.count),
      trimmed.utf8.allSatisfy(ascii.contains), trimmed.first?.isLetter == true
    else { return nil }
    return trimmed
  }
  static func studyKey(alias: String, modelVersion: String) -> String? {
    guard let alias = cohortAlias(alias), (1...48).contains(modelVersion.utf8.count) else {
      return nil
    }
    let chars = Set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789./_-".utf8)
    guard modelVersion.utf8.allSatisfy(chars.contains) else { return nil }
    return alias + ":" + modelVersion
  }
  static func validStudyKey(_ key: String) -> Bool {
    let items = key.split(separator: ":", omittingEmptySubsequences: false)
    return items.count == 2
      && studyKey(alias: String(items[0]), modelVersion: String(items[1])) == key
  }
  var isStudyPair: Bool {
    kind == .manual && studyCohort != nil && predictedDbm?.isFinite == true
      && manualRsrpDbm?.isFinite == true
  }
  /// Explicitly reviewed pairs only. The study file never includes GPS, time or personal notes.
  static func studyCSV(_ notes: [Self]) -> String {
    var rows = ["sample_id,walk_id,cohort,source,predicted_dbm,reference_dbm"]
    for n in notes where n.isStudyPair {
      guard let cohort = n.studyCohort, Self.validStudyKey(cohort),
        let p = n.predictedDbm, let r = n.manualRsrpDbm
      else { continue }
      rows.append(
        [n.id.uuidString, n.walkId, cohort, "manual_rsrp", String(p), String(r)].joined(
          separator: ","))
    }
    return rows.joined(separator: "\n") + "\n"
  }
  static func rsrp(_ text: String) -> Double? {
    guard let x = Double(text.trimmingCharacters(in: .whitespacesAndNewlines)),
      x.isFinite, (-160 ... -20).contains(x)
    else { return nil }
    return x
  }
  static func score(latencyMs: Double?, throughputMbps: Double?) -> Double? {
    var terms: [Double] = []
    if let x = latencyMs, x.isFinite, x >= 0 { terms.append(max(0, min(100, (500 - x) / 4.8))) }
    if let x = throughputMbps, x.isFinite, x >= 0 { terms.append(max(0, min(100, x * 2))) }
    return terms.isEmpty ? nil : terms.reduce(0, +) / Double(terms.count)
  }
  static let maxNotes = 5000
  /// Default export has no timestamp, location or free-text context; these can identify a walk.
  static func csv(_ notes: [Self], includeLocations: Bool = false) -> String {
    let headers = [
      "walk_id", "source", "manual_rsrp_dbm", "predicted_dbm", "proxy_score", "latency_ms",
      "throughput_mbps",
    ]
    func number(_ x: Double?) -> String { x.map { String($0) } ?? "" }
    var rows = [
      headers
        + (includeLocations
          ? ["latitude", "longitude", "horizontal_accuracy_m", "timestamp_utc"] : [])
    ]
    let iso = ISO8601DateFormatter()
    for s in notes {
      var row = [
        s.walkId, s.kind.rawValue, number(s.manualRsrpDbm), number(s.predictedDbm),
        number(s.proxyScore), number(s.latencyMs), number(s.throughputMbps),
      ]
      if includeLocations {
        row += [
          number(s.latitude), number(s.longitude), number(s.horizontalAccuracyM),
          iso.string(from: s.timestamp),
        ]
      }
      rows.append(row)
    }
    return rows.map { $0.joined(separator: ",") }.joined(separator: "\n") + "\n"
  }
}
