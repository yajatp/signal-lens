import Combine
import CoreLocation
import Foundation

@MainActor
final class LocationManager: NSObject, ObservableObject, CLLocationManagerDelegate {
  @Published private(set) var location: CLLocation?
  @Published private(set) var message: String?
  @Published private(set) var isActive = false
  private let manager = CLLocationManager()
  private var wantsFix = false

  override init() {
    super.init()
    manager.delegate = self
    manager.desiredAccuracy = kCLLocationAccuracyNearestTenMeters
    // Do not request permission or start updates on launch.
  }
  func start() {
    wantsFix = true
    switch manager.authorizationStatus {
    case .notDetermined: manager.requestWhenInUseAuthorization()
    case .authorizedAlways, .authorizedWhenInUse:
      message = "Waiting for a recent location…"
      isActive = true
      manager.startUpdatingLocation()
    default:
      message =
        "Location is off. You can still use the Atlas, choose a point on the live map, or save a manual note without GPS."
      isActive = false
    }
  }
  func stop() {
    wantsFix = false
    manager.stopUpdatingLocation()
    location = nil
    isActive = false
    message = nil
  }
  var recent: CLLocation? {
    guard isActive, let l = location, l.horizontalAccuracy >= 0,
      abs(l.timestamp.timeIntervalSinceNow) <= 30
    else { return nil }
    return l
  }
  nonisolated func locationManager(
    _ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]
  ) {
    guard let l = locations.last else { return }
    Task { @MainActor in
      guard self.wantsFix else { return }
      self.location = l
      self.message = nil
    }
  }
  nonisolated func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
    Task { @MainActor in
      guard self.wantsFix else { return }
      if self.manager.authorizationStatus != .notDetermined { self.start() }
    }
  }
  nonisolated func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
    Task { @MainActor in
      self.message = "No recent GPS fix. Try outside or continue without location."
    }
  }
}
