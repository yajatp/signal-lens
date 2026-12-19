import Foundation

#if canImport(FoundationNetworking)
  import FoundationNetworking
#endif

/// Read-only regional service. Device measurements never pass through this API.
enum APIClient {
  static let defaultBackend = "http://localhost:8000"
  static var configured: String {
    UserDefaults.standard.string(forKey: "backendURL") ?? defaultBackend
  }
  static func validated(_ raw: String) -> URL? {
    guard let c = URLComponents(string: raw.trimmingCharacters(in: .whitespacesAndNewlines)),
      let host = c.host, !host.isEmpty,
      c.user == nil, c.password == nil, c.query == nil, c.fragment == nil,
      c.scheme == "https"
        || (c.scheme == "http"
          && ["localhost", "127.0.0.1", "::1", "[::1]"].contains(host.lowercased()))
    else { return nil }
    return c.url
  }
  enum Failure: LocalizedError {
    case address, http(Int), response
    var errorDescription: String? {
      switch self {
      case .address: return "Set a valid HTTPS backend URL (or HTTP localhost for the simulator)."
      case .http(let s):
        return
          "The configured backend returned HTTP \(s). Check its data installation and settings."
      case .response: return "The backend did not return an HTTP prediction response."
      }
    }
  }
  static func get<T: Decodable>(
    _ path: String, lat: Double, lon: Double, extras: [URLQueryItem] = [], as type: T.Type
  ) async throws -> T {
    guard let base = validated(configured),
      var c = URLComponents(url: base.appendingPathComponent(path), resolvingAgainstBaseURL: false)
    else { throw Failure.address }
    c.queryItems =
      [
        URLQueryItem(name: "lat", value: String(lat)),
        URLQueryItem(name: "lon", value: String(lon)),
      ] + extras
    guard let u = c.url else { throw Failure.address }
    var req = URLRequest(url: u)
    req.timeoutInterval = 15
    req.cachePolicy = .reloadIgnoringLocalCacheData
    // Coordinates are sensitive: no disk cache, cookies or auth challenge persistence.
    let config = URLSessionConfiguration.ephemeral
    config.urlCache = nil
    config.httpCookieStorage = nil
    config.urlCredentialStorage = nil
    let session = URLSession(configuration: config, delegate: RejectRedirects(), delegateQueue: nil)
    defer { session.finishTasksAndInvalidate() }
    let (data, response) = try await session.data(for: req)
    guard let h = response as? HTTPURLResponse else { throw Failure.response }
    guard (200..<300).contains(h.statusCode) else { throw Failure.http(h.statusCode) }
    return try JSONDecoder().decode(type, from: data)
  }
  static func predict(lat: Double, lon: Double) async throws -> Prediction {
    try await get("predict", lat: lat, lon: lon, as: Prediction.self)
  }
  static func towers(lat: Double, lon: Double, limit: Int = 50) async throws -> [Tower] {
    try await get(
      "towers", lat: lat, lon: lon, extras: [URLQueryItem(name: "limit", value: String(limit))],
      as: [Tower].self)
  }
}
private final class RejectRedirects: NSObject, URLSessionTaskDelegate {
  func urlSession(
    _ session: URLSession, task: URLSessionTask,
    willPerformHTTPRedirection response: HTTPURLResponse,
    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void
  ) {
    completionHandler(nil)  // never forward map coordinates to a different destination
  }
}
