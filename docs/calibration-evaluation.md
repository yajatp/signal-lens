# Calibration notebook | what would it take to trust a prediction?

A red patch on a map is a hypothesis, not a measured dead zone. This offline benchmark answers a smaller question: **if we estimate one power offset on other walks, how much does it help on an unseen walk from the same study?** The bundled data are synthetic, including the reference readings. The report is reproducible without PostGIS, network access, packages, GPS, or a carrier key. Nothing is uploaded.

## Quick start

From the repository root:

```sh
python3 backend/scripts/evaluate_walks.py
python3 backend/tests/test_evaluate_walks.py
```

The printed report is the same JSON used by the companion's validation view: [calibration.json](../web/data/calibration.json). The [fixture CSV](../data/calibration/synthetic_walks.csv) contains only walk aliases, numeric comparisons and data-quality flags, not locations. To recreate both shipped artifacts:

```sh
python3 backend/scripts/make_walk_fixture.py > data/calibration/synthetic_walks.csv
python3 backend/scripts/evaluate_walks.py --output web/data/calibration.json
```

## Study design

- **Estimand:** error for a new walk drawn from a comparable measurement setup. Hold out *all* rows from each walk. Do not split interleaved readings at random; location- and time-neighboring samples could otherwise appear on both sides.
- **Baseline:** unadjusted model output in dBm. **Candidate:** add the median of (reference − predicted) over the other walks' eligible training rows. Refit for each held-out walk. The held-out references affect reported error, never the fitted offset.
- **Error:** prediction − reference, in dB. Mean absolute error (MAE) measures magnitude without cancellation; positive signed bias indicates overprediction (less negative predicted dBm). The overall results pool held-out rows, so longer walks carry more weight. Report per-walk errors alongside them. No model-selection step, trained network, confidence interval or deployed calibration is implied.
- **Fixture:** four fictional walks, 26 eligible paired rows. The generator uses the repository's log-distance function, illustrative roof/terrain penalties and fixed, deliberately different walk offsets/noise. Two additional rows exercise a probe-source exclusion and a missing-reference exclusion. The reference generator is not an RF instrument. These evaluation walks are a controlled numerical fixture, not a reconstruction of the companion map's route.

| Held-out walk | Train / test | Fitted offset (dB) | Raw MAE (dB) | Corrected MAE (dB) |
|---|---:|---:|---:|---:|
| arcade | 18 / 8 | −2.85 | 5.93 | 3.08 |
| courtyard | 19 / 7 | −3.40 | 3.80 | 0.83 |
| ridge | 21 / 5 | −4.40 | 1.88 | 6.28 |
| terrace | 20 / 6 | −4.40 | 2.85 | 1.55 |

Pooled fixture MAE moves **3.87 → 2.73 dB**; signed bias moves **+3.14 → −0.51 dB**. Three of four walks improve. On *ridge*, training learned a negative offset but the held-out reference went in the opposite direction; making its predictions even lower worsened MAE. That counterexample is the reason the report doesn't present one positive number as proof that calibration improves cellular predictions. A different geometry, transmitter, device or firmware can change what transfers.

## Bring a local field study

Copy these six headers into a private CSV:

```csv
sample_id,walk_id,cohort,source,predicted_dbm,reference_dbm
```

Give each paired sample a unique ID. Use the same walk ID for every row collected on that walk. `cohort` identifies one compatible measurement setup: device, carrier, radio/band, manual metric, model version, and power reference. Use `manual_rsrp` only for a contemporaneous manual RSRP reading in dBm; do not substitute signal bars, Wi-Fi readings, throughput, or a 0–100 quality score. Cells with no valid reference are missing, not zero. Export a timestamped model snapshot separately and align it with the consented, stationary reading; don't later match whichever prediction minimizes its error. Input to this benchmark is the reduced **paired CSV**, not the raw app session export; a real field dataset needs reviewing and pairing first.

```sh
python3 backend/scripts/evaluate_walks.py /path/to/private-pairs.csv --source manual_rsrp
```

The report discards unselected source types, missing keys or nonnumeric/nonfinite/out-of-scope power values. It rejects duplicate eligible-source IDs, malformed headers, mixed cohorts and fewer than two eligible walks. Methods checks use an intentionally wide −200…−1 dBm input envelope, not an assertion about a particular radio. For real-mode output, walks are anonymized and individual pairs are omitted. Do not publish individual routes, cell identifiers or personal coordinates. For named output files, the CLI refuses to overwrite the input CSV or write field reports beneath the shipped `web/` directory. Keep any shell-redirected output private too.

**Before claiming physical accuracy:** the generic link budget represents assumed received power, not a calibrated RSRP reference. Verify carrier, cell/band identity and effective reference-power basis where available; otherwise label the offset as an exploratory empirical mapping and do not call raw error physical model accuracy. Reference values transcribed on a different cell invalidate that comparison. Test on independent days and areas, inspect held-out worsening and tail cases, document missing readings, and keep a final untouched set. If too few comparable walks exist, say so. Nothing in the demo substitutes for independent device measurements.
