import Combine
import Foundation
import Network

/// User-triggered, cellular-only TLS handshake + bounded HTTPS download.
@MainActor
final class SignalProxyMonitor: ObservableObject {
  struct Result {
    let at: Date, latency: Double?, throughput: Double?
    var score: Double? { FieldNote.score(latencyMs: latency, throughputMbps: throughput) }
  }
  @Published private(set) var last: Result?
  @Published private(set) var probing = false
  @Published private(set) var message: String?
  private var session: CellProbe?
  var recent: Result? {
    guard let last, Date().timeIntervalSince(last.at) <= 30 else { return nil }
    return last
  }
  func probe() {
    guard !probing else { return }
    last = nil
    message = nil
    probing = true
    let task = CellProbe()
    session = task
    task.run { [weak self, weak task] latency, throughput in
      Task { @MainActor in
        guard let self, let task, self.session === task else { return }
        self.session = nil
        self.probing = false
        self.last = Result(at: Date(), latency: latency, throughput: throughput)
        self.message =
          latency == nil
          ? "Cellular HTTPS endpoint unavailable. This is not a radio-power measurement." : nil
      }
    }
  }
  func stop() {
    session?.cancel()
    session = nil
    probing = false
    last = nil
    message = nil
  }
}

/// All mutable network state lives on one serial queue, including the timeout and cancellation.
private final class CellProbe: @unchecked Sendable {
  private let queue = DispatchQueue(label: "signal-lens.explicit-cell-probe")
  private let link: NWConnection
  private var done: ((Double?, Double?) -> Void)?
  private var start: UInt64 = 0, bodyStart: UInt64 = 0, bytes = Data()
  private var handshake: Double?
  private let expected = 262_144
  init() {
    let parameters = NWParameters.tls
    parameters.requiredInterfaceType = .cellular
    link = NWConnection(host: "speed.cloudflare.com", port: .https, using: parameters)
  }
  private func elapsed(_ since: UInt64) -> Double {
    Double(DispatchTime.now().uptimeNanoseconds - since) / 1e9
  }
  func run(_ reply: @escaping (Double?, Double?) -> Void) {
    queue.async {
      self.done = reply
      self.start = DispatchTime.now().uptimeNanoseconds
      self.link.stateUpdateHandler = { [weak self] state in
        guard let self, self.done != nil else { return }
        switch state {
        case .ready:
          self.handshake = self.elapsed(self.start) * 1000
          self.bodyStart = DispatchTime.now().uptimeNanoseconds
          let text =
            "GET /__down?bytes=262144 HTTP/1.1\r\nHost: speed.cloudflare.com\r\nConnection: close\r\nAccept-Encoding: identity\r\n\r\n"
          self.link.send(
            content: Data(text.utf8),
            completion: .contentProcessed { [weak self] err in
              if err != nil { self?.finish(nil) } else { self?.receive() }
            })
        case .failed(_), .cancelled: self.finish(nil)
        default: break
        }
      }
      self.link.start(queue: self.queue)
      self.queue.asyncAfter(deadline: .now() + 10) { [weak self] in self?.finish(nil) }
    }
  }
  func cancel() { queue.async { self.finish(nil) } }
  private func receive() {
    guard done != nil else { return }
    link.receive(minimumIncompleteLength: 1, maximumLength: 32_768) {
      [weak self] chunk, _, complete, error in
      guard let self, self.done != nil else { return }
      if let chunk { self.bytes.append(chunk) }
      if self.bytes.count > self.expected + 16_384 || error != nil {
        self.finish(nil)
        return
      }
      if complete {
        let rate: Double?
        if let r = self.bytes.range(of: Data([13, 10, 13, 10])),
          let header = String(data: self.bytes[..<r.lowerBound], encoding: .utf8)?.lowercased(),
          header.hasPrefix("http/1.1 200 "), !header.contains("transfer-encoding:"),
          self.bytes.count - r.upperBound == self.expected
        {
          rate = Double(self.expected * 8) / max(0.000001, self.elapsed(self.bodyStart)) / 1e6
        } else {
          rate = nil
        }
        self.finish(rate)
      } else {
        self.receive()
      }
    }
  }
  private func finish(_ rate: Double?) {
    guard let reply = done else { return }
    done = nil
    link.stateUpdateHandler = nil
    link.cancel()
    reply(handshake, rate)
  }
}
