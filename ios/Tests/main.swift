import Foundation

// Executable contract tests for native model/transport components. No Apple UI SDK required.
var count = 0
func check(_ test: @autoclosure () -> Bool, _ message: String) {
  guard test() else { fatalError("FAIL: " + message) }
  count += 1
}
let source = URL(fileURLWithPath: CommandLine.arguments[1])
let atlas = try DemoAtlas.decode(Data(contentsOf: source))
check(atlas.scenario.landmarks.count >= 4, "four navigable anchor receivers")
let points = Dictionary(
  uniqueKeysWithValues: atlas.scenario.landmarks.map { ($0.id, atlas.sample($0.sampleId)!) })
let a = points["plaza"]!
let b = points["arcade"]!
let c = points["ridge"]!
let gap = points["gap"]!
check(
  a.towerId == b.towerId && a.obstructionCount == 0 && b.obstructionCount == 2,
  "common transmitter, different roof evidence")
check(a.predictedDbm! > b.predictedDbm!, "depot lower than open plaza")
check(c.terrainPenaltyDb! > 0 && c.obstructionCount == 0, "ridge terrain only")
check(
  gap.predictedDbm == nil && gap.terrainPenaltyDb == nil && gap.obstructionCount == nil,
  "unknown is never zero")
for p in [a, b, c] {
  let derived = p.baselineDbm! - p.obstructionPenaltyDb! - p.terrainPenaltyDb!
  check(abs(p.predictedDbm! - derived) < 0.02, "rounded link budget reconciles")
}
check(
  FieldNote.rsrp("-98") == -98 && FieldNote.rsrp("NaN") == nil && FieldNote.rsrp("3") == nil,
  "strict RSRP input")
check(
  FieldNote.score(latencyMs: nil, throughputMbps: nil) == nil,
  "absent network metrics remain absent")
check(
  FieldNote.score(latencyMs: 20, throughputMbps: 50) == 100
    && FieldNote.score(latencyMs: -1, throughputMbps: nil) == nil, "connectivity score range")
let id = UUID()
let manual = FieldNote(
  id: id, timestamp: Date(), walkId: "walk-a", kind: .manual, latitude: 32.34567,
  longitude: -96.12345, horizontalAccuracyM: 5, proxyScore: nil, latencyMs: nil,
  throughputMbps: nil, manualRsrpDbm: -98, predictedDbm: -91, context: "do not export this")
let proxy = FieldNote(
  id: UUID(), timestamp: Date(), walkId: "walk-a", kind: .walk, latitude: nil, longitude: nil,
  horizontalAccuracyM: nil, proxyScore: 67, latencyMs: 80, throughputMbps: 30, manualRsrpDbm: nil,
  predictedDbm: nil, context: "")
let basic = FieldNote.csv([manual, proxy])
check(
  !basic.contains("latitude") && !basic.contains("32.34567") && !basic.contains("do not export"),
  "privacy-by-default")
check(
  FieldNote.csv([manual], includeLocations: true).contains("32.34567"),
  "location only on explicit export")
check(
  FieldNote.studyCSV([manual, proxy]).split(separator: "\n").count == 1,
  "unverified and proxy rows excluded")
var verified = manual
verified.studyCohort = FieldNote.studyKey(alias: "CohortA", modelVersion: "SL-link/2.0")
let report = FieldNote.studyCSV([verified, proxy])
check(
  report.contains("walk-a,CohortA:SL-link/2.0,manual_rsrp,-91.0,-98.0")
    && !report.contains("latitude"), "evaluation columns and source")
check(
  FieldNote.cohortAlias("Pilot A,=evil") == nil && FieldNote.cohortAlias("=FORMULA") == nil,
  "invalid cohort excluded from CSV")
check(
  APIClient.validated("http://localhost:8000") != nil
    && APIClient.validated("https://lab.example/api") != nil, "private development configurations")
check(
  APIClient.validated("http://remote.example") == nil
    && APIClient.validated("https://user:pass@lab.example") == nil
    && APIClient.validated("file:///etc/passwd") == nil, "reject insecure/nonbackend URLs")
if CommandLine.arguments.count > 2 {
  var repeats: [FieldNote] = []
  for i in 0..<2 {
    var r = FieldNote(
      id: UUID(), timestamp: Date(), walkId: "walk-\(i)", kind: .manual, latitude: nil,
      longitude: nil, horizontalAccuracyM: nil, proxyScore: nil, latencyMs: nil,
      throughputMbps: nil, manualRsrpDbm: Double(-96 - i), predictedDbm: -92, context: "")
    r.studyCohort = FieldNote.studyKey(alias: "NativeFixture", modelVersion: "SL-link/2.0")
    repeats.append(r)
  }
  try FieldNote.studyCSV(repeats).write(
    toFile: CommandLine.arguments[2], atomically: true, encoding: .utf8)
}
print(
  "Native core: \(count) executable checks passed; \(atlas.samples.count) synthetic receivers, no coordinates exported by default."
)
if CommandLine.arguments.count > 3 {
  // Volatile only: the test never alters the developer's configured iOS backend.
  UserDefaults.standard.setVolatileDomain(
    ["backendURL": "http://127.0.0.1:" + CommandLine.arguments[3]],
    forName: UserDefaults.argumentDomain)
  let observed = try await APIClient.predict(lat: 1, lon: 2)
  check(
    observed.status == "no_tower" && observed.predictedDbm == nil && observed.linkBudget == nil
      && observed.lat == 1, "real HTTP GET and unknown data decoding")
  do {
    _ = try await APIClient.towers(lat: 1, lon: 2)
    fatalError("unexpected success")
  } catch APIClient.Failure.http(503) { count += 1 }
  do {
    _ = try await APIClient.get("redirect", lat: 1, lon: 2, as: Prediction.self)
    fatalError("redirect followed")
  } catch APIClient.Failure.http(302) { count += 1 }
  print(
    "Transport incl. no-tower, HTTP failure and refused redirect: \(count) total executable Swift checks."
  )
}
