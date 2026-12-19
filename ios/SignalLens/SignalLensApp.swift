import SwiftUI

@main
struct SignalLensApp: App {
  @StateObject private var location = LocationManager()
  @StateObject private var proxy = SignalProxyMonitor()
  @StateObject private var notebook = WalkTestRecorder()
  @Environment(\.scenePhase) private var phase
  var body: some Scene {
    WindowGroup {
      ContentView().environmentObject(location).environmentObject(proxy).environmentObject(notebook)
        .onChange(of: phase) { _, next in
          // Locking the phone or leaving the app pauses this walk; the user must explicitly resume.
          if next == .background {
            notebook.pauseForBackground()
            location.stop()
            proxy.stop()
          }
        }
    }
  }
}
