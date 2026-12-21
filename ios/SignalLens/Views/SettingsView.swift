import SwiftUI

struct SettingsView: View {
  @AppStorage("backendURL") private var saved = APIClient.defaultBackend
  @State private var draft = ""
  @State private var feedback = ""
  @FocusState private var editing: Bool
  var body: some View {
    NavigationStack {
      Form {
        Section("Optional private backend") {
          VStack(alignment: .leading, spacing: 6) {
            Text("Server address").font(.subheadline.bold())
            TextField("https://your-private-backend", text: $draft)
              .textInputAutocapitalization(.never)
              .autocorrectionDisabled().keyboardType(.URL)
              .accessibilityLabel("Server address")
              .accessibilityIdentifier("settings.address")
              .focused($editing).submitLabel(.done)
              .onSubmit { editing = false }
          }
          LabeledContent("Current server", value: APIClient.validated(saved)?.host ?? "Not configured")
          Button("Save backend") {
            guard let url = APIClient.validated(draft) else {
              feedback =
                "Use HTTPS, or HTTP localhost in the simulator. No username, password, query or fragment."
              return
            }
            saved = url.absoluteString
            editing = false
            feedback = "Saved. No connection was made."
          }
          if !feedback.isEmpty { Text(feedback).font(.footnote) }
          Text("Live estimates need a server with regional data. Use HTTPS on iPhone. HTTP localhost is for simulator development.")
            .font(.footnote).foregroundStyle(.secondary)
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
      }.navigationTitle("Settings")
        .scrollDismissesKeyboard(.interactively)
        .onAppear { draft = saved; feedback = "" }
        .onChange(of: draft) { _, _ in feedback = "" }
    }
  }
}
