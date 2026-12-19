import SwiftUI

struct ContentView: View {
  var body: some View {
    TabView {
      AtlasScreen().tabItem { Label("Atlas", systemImage: "map") }
      MapScreen().tabItem { Label("Live map", systemImage: "antenna.radiowaves.left.and.right") }
      WalkTestView().tabItem { Label("Walk", systemImage: "figure.walk") }
      CalibrationView().tabItem { Label("Field note", systemImage: "square.and.pencil") }
      SettingsView().tabItem { Label("Settings", systemImage: "gearshape") }
    }
    .tint(Color(red: 0.09, green: 0.46, blue: 0.41))
  }
}
