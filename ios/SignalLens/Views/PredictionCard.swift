import SwiftUI

struct PredictionCard: View {
  let prediction: Prediction
  let onDismiss: () -> Void
  var body: some View {
    VStack(alignment: .leading, spacing: 8) {
      HStack {
        Text("Estimated received power").font(.caption.monospaced().bold())
        Spacer()
        Button(action: onDismiss) { Image(systemName: "xmark.circle").frame(width: 44, height: 44) }.accessibilityLabel(
          "Dismiss prediction")
      }
      Text(
        prediction.status == "modeled"
          ? AtlasScreen.power(prediction.predictedDbm) : "Complete estimate unavailable"
      ).font(.title2.bold())
      Text(prediction.explanation).font(.subheadline)
      if prediction.status == nil {
        Text(
          "Older backend: evidence completeness not reported. Update it before interpreting losses."
        ).font(.footnote)
      }
      LabeledContent("Candidate tower", value: prediction.towerId ?? "Unknown")
      LabeledContent("Distance baseline", value: AtlasScreen.power(prediction.baselineDbm))
      LabeledContent(
        "Building loss", value: AtlasScreen.loss(prediction.linkBudget?.obstructionPenaltyDb))
      LabeledContent(
        "Terrain loss", value: AtlasScreen.loss(prediction.linkBudget?.terrainPenaltyDb))
      if let available = prediction.terrainSamplesAvailable,
        let needed = prediction.terrainSamplesRequired, needed > 0
      {
        LabeledContent("Terrain samples", value: "\(available) / \(needed)")
      }
      if let evidence = prediction.evidence, !evidence.isEmpty {
        DisclosureGroup("Assumptions & evidence") {
          ForEach(evidence, id: \.self) { Text($0).font(.footnote) }
        }
      }
      Text("Not a device reading or confirmed serving cell.").font(.footnote).foregroundStyle(
        .secondary)
    }.font(.subheadline).fieldPlate().padding(.horizontal)
  }
}
