# Signal Lens field-test protocol

**This is a test plan, not field evidence.** The most informative first test is one consented, stationary-assisted pair collection repeated on a different walk, using the same receiver, radio context and model release. If a reference cannot be identified, document that. Do not substitute signal bars or a fast speed test.

## 1. Dry run first

- Prove that the [synthetic Atlas](../web/README.md) and [offline evaluation](calibration-evaluation.md) are reproducible before bringing a device outdoors. Use the [release readiness checklist](release-readiness.md) to sign a local build. Confirm the app opens into Atlas without location or network-probe permission and works if location is denied.
- For pairing with a regional model, on a private HTTPS backend load the intended area's authorized cells, mapped footprints and planned terrain cache. Use public-safe test waypoints and do not turn on remote elevation by default for participants. Without selected data a withheld result is correct; do not replace missing values with zero. Keep `MEASUREMENTS_ENABLED=false`. Disable request query logging at the reverse proxy as well as the app.
- Check one expected complete site, one site with missing inputs, and a falling-back/offline request. Confirm the actual model release and parameters. The model selects a **candidate** from imported cells using proximity and assumes frequency, transmitter height and EIRP. Being on the same network or standing near a mast is not proof the candidate matches the observed cell. If the operator cannot verify identity and the intended radio context, do not call the notebook pair verified.

## 2. Agree on what to collect

Record a private protocol before reading the values: reason for study, fixed sites and order, receiver height/orientation, number of readings per stop and aggregation rule (for example, a median of three stable readings), maximum time window, compatible carrier/radio band, minimum position precision, model version/parameters, what is missing, and the decision threshold for a follow-on study. Include location/time handling and retention in participant consent. Use route sections and stop codes not home/school addresses, in public pedestrian spaces where collection is safe and allowed. Stand still away from traffic for any phone interaction; avoid testing while driving. No passive route tracking or covert measurements.

For a workflow pilot use **at least two independent walks**; aim for four or more on separated sessions/locations before interpreting fold counts. Make a new walk group at the start of each independent outing and retain one group for all repeated stops in that walk. If a protocol repeats the same route closely across walks, interpret this as test-retest on that route, not spatial transfer. For an unseen-area claim, split by area and day as appropriate and keep a final series unseen during method selection. Four walks do not justify narrow error bars; treat walk as the analysis unit, not a series of independent samples.

## 3. One stop, one reviewed pair (if available)

1. In **Walk**, start a local walk with GPS only after consent. Check that GPS denial does not disable Atlas. Pause or finish whenever the participant asks; never leave background collection running.
2. At a planned stop while stationary, capture the manual reference in dBm from a supported phone's serving-cell Field Test view. Prefer one specified technology and reference convention for the entire study, such as LTE RSRP; do not mix 5G SS-RSRP with LTE RSRP, or use RSRQ, RSSI, a neighboring-cell display, Wi-Fi, bars, throughput or a network proxy. Field Test labels and availability vary by model/OS/network. If the displayed reading is missing, stale, of unknown type or the cell changes, mark unpaired.
3. On return to Signal Lens explicitly resume the same active walk if the app paused. In **Field note**, attach a recent GPS fix and tap **Fetch model at this location** only if the private backend and any onward disclosures are approved. Check the candidate, radio/band, assumptions and timing against the manual reading. Map identifiers into the same form before comparing; a PCI alone or technology code cannot verify a globally identified serving cell. If the tools cannot resolve the match, leave the verification toggle off.
4. Enter the reading and, only if matched, use **I verified cell, timing and comparable radio conditions** and an anonymous cohort alias such as `PilotA`. The app appends the actual model version. Its pairing checks require a reviewed GPS uncertainty of at most 25 m, being within 15 m of the sampled point and saving the model snapshot within 60 seconds of fetching it. Independently assess the reference timestamp: a recent model request does not make a stale device reference contemporaneous. Do not change a prediction point afterward to make its reading match.
5. **Save manual field note**. An unmatched observation can still be saved locally; it is excluded from the paired export. Record missing-case reasons and candidate/band switches separately without attaching unnecessary personal data. **Finish** to define an independent walk boundary.

## 4. Export and evaluate

Use **Walk → Save paired study CSV** (default filename `signal-lens-paired-study.csv`) to export reviewed rows. This path includes the six evaluator columns only, not timestamp, coordinates or free-text note. It is separate from **Save notebook CSV**, which can include exact locations/timestamps if deliberately opted in. Treat even location-free exports as private study files. If cohorts/configurations differ, evaluate separately; don't combine unclear reference conventions just to increase sample size.

```sh
# From repository root. Private local files, not a web upload.
python3 backend/scripts/evaluate_walks.py /private/path/signal-lens-paired-study.csv \
  --source manual_rsrp --output /private/path/signal-lens-pilot-report.json
```

Read the number of walks, eligible pairs and exclusion reasons first. Report attempted-but-unpaired stops alongside the evaluator's excluded rows (unpaired notes are not exported). Check signed bias and MAE per walk as well as the pooled estimate, and inspect any worse walks. Report unmatched cells, missing terrain and selection bias; longer walks otherwise dominate row-pooled MAE. Do not tune the model repeatedly on the same held-out outcomes and then call that an independent test. Keep raw exports private; discard them and the local notebook according to consent and retention decisions. Clearing the notebook does not delete previously exported files.

## 5. What the pilot can support

- **Product pass:** Atlas works without GPS, permission denials leave it usable, a successful private prediction and a withheld result have the right labels, the field notebook survives app reopen, and one eligible group export reproduces the expected schema without coordinates. For calibration, a one-walk export is a useful plumbing check but must fail eligibility for held-out error.
- **Exploratory model result:** at least two independent, compatible held-out groups were evaluated; sample/exclusion counts and adverse folds are visible. The reference quantity (RSRP) is not the model's generic received power. Unless effective reference-signal power and radio/cell match are established, this comparison is an empirical mapping in one cohort, not a physical accuracy claim.
- **No geographic/carrier launch claim:** if identity, geometry, timing, reference compatibility, sample size or availability stay unresolved, report the limitation instead of failing open. Broader claims require independently collected validation across more days/areas/appropriate device and carrier contexts, with a separate untouched test set and an explicitly justified error target. This model is not for emergency communications, navigation safety, or carrier ranking.
