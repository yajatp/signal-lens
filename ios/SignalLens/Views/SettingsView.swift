import SwiftUI

struct SettingsView: View {
  @AppStorage("backendURL") private var saved = APIClient.defaultBackend
  @State private var draft = ""
  @State private var feedback = ""
  var body: some View {
    NavigationStack {
      Form {
        Section("Optional private backend") {
          TextField("https://your-private-backend", text: $draft).textInputAutocapitalization(
            .never
          )
          .autocorrectionDisabled().keyboardType(.URL)
          Button("Save backend") {
            guard let url = APIClient.validated(draft) else {
              feedback =
                "Use HTTPS, or HTTP localhost in the simulator. No username, password, query or fragment."
              return
            }
            saved = url.absoluteString
            feedback = "Saved. No connection was made."
          }
          Text(
            feedback.isEmpty
              ? "Simulator: HTTP localhost is allowed. On a physical iPhone, configure an HTTPS service you control. A populated regional database is required for live requests."
              : feedback
          ).font(.footnote)
        }
        Section("Three different kinds of evidence") {
          Label("Model · estimated received power, dBm", systemImage: "map")
          Label("Field Test · manually entered RSRP, dBm", systemImage: "square.and.pencil")
          Label("Connectivity · timed transfer and TLS connection, not dBm", systemImage: "timer")
        }
        Section("Your data") {
          Text(
            "The synthetic Atlas uses bundled data only. Live map tiles come from Apple. A tap selects a position locally; Predict sends it to your backend. Location and network probing are off at launch. No analytics, automatic uploads or background walk logging."
          )
        }
      }.navigationTitle("Settings").onAppear { draft = saved }
    }
  }
}
