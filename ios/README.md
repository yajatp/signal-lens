# Field notebook · iOS 17+
Signal Lens opens on **Atlas**, a bundled extract of the same fictional Meridian Ward used in the browser. Nothing requests your location, downloads map tiles, contacts a server, or probes the network on launch. Pin Open plaza, select Depot shadow and inspect the signed distance, roof and terrain contributions. Inspect Unsurveyed corner to see the difference between missing evidence and zero loss.

## Build on a Mac
Install Xcode and XcodeGen, then run from `ios/`. The hosted workflow uses Xcode 26.2 for an unsigned Release build and simulator tests. The app deployment target is iOS 17; [Apple’s separate App Store upload floor](https://developer.apple.com/support/upcoming-requirements/requirement-20260428a/) is Xcode 26 and iOS 26 SDK:
```bash
xcodegen generate
xcodebuild -scheme SignalLens -destination 'generic/platform=iOS Simulator' CODE_SIGNING_ALLOWED=NO build
open SignalLens.xcodeproj
```
For the committed Apple UI smoke tests, run `xcodebuild -scheme SignalLens -showdestinations` and use an installed iOS 17+ iPhone simulator's ID:
```bash
xcodebuild -scheme SignalLens -destination 'platform=iOS Simulator,id=YOUR_SIMULATOR_UDID' CODE_SIGNING_ALLOWED=NO test
```
The UI suite pins an offline reference and changes the second receiver inside Compare, checks a missing-data receiver, verifies the live map is opt-in, and exercises manual input validation, walk/probe controls and backend field labels without reading GPS or contacting a server. It is separate from the Linux core checks and runs in the public repository's [iPhone simulator workflow](https://github.com/yajatp/signal-lens/actions/workflows/ios-tests.yml), without signing secrets or a live RF backend. Check the Actions run for its actual outcome.
Select an iPhone simulator or a signed physical-device target in Xcode. Only the live map needs a regional backend. Set a private **HTTPS** service in Settings (HTTP localhost is permitted for simulator development). Read-only map requests send the selected coordinate; a live backend with remote elevation enabled may forward rounded coordinates. Use the cached-only backend for private fieldwork. Apple Maps requests tiles when the live map is opened.

## Run the native core checks (Swift 6 tested on Linux)
```bash
./scripts/verify-native.sh
```
This parses the app Swift sources, checks that the native atlas is up to date, compiles an executable using Foundation, verifies the keyless receivers, RF/exposure arithmetic, missing data, privacy and evaluation exports, then exercises the URL client against a short-lived loopback HTTP fixture (including non-success status and redirect refusal). It invokes the same offline evaluation used by the browser on two synthetic walk pairs. No iOS simulator, PostGIS or physical RF measurement is involved. This is **not** an Apple-SDK build or a device performance test. Set `SWIFTC=/path/to/swiftc` to use another installed compiler.

## Real-device checklist
1. On fresh install, open Atlas without privacy prompts. Turn on larger Dynamic Type or VoiceOver. Pin an anchor, change the receiver, then inspect the unknown corner.
2. Open Live map deliberately. Tap to select a receiver (or use Select map center), **then** Predict selected point. No result is coverage evidence without underlying inputs. Use GPS requires separate location permission; denial leaves the synthetic Atlas usable.
3. Start local walk with GPS. The notebook retains a recent foreground fix at most every ten seconds. Leaving the app pauses: after consulting iPhone Field Test, explicitly resume to retain the same walk group. Finish creates a boundary before the next independent walk. Never split one continuous session to inflate validation.
4. The optional one-shot Cloudflare probe uses cellular TLS only. A valid, complete 256 KiB response yields an application transfer rate; otherwise the value is unavailable. The TLS connection time is not an ICMP ping. Neither metric is dBm.
5. Stationary, transcribe a serving-cell RSRP while it is fresh. You may save **without a location**. For a paired study, resume your current walk; enable GPS on Field note, fetch a model snapshot and compare the actual candidate/cell, band and measurement context. If you cannot verify them, do not opt into the paired export. Review/saving must occur within 60 seconds of model fetch and within 15 m of the sampled position; a reviewed GPS fix must have ≤25 m reported horizontal uncertainty. The app cannot verify carrier or serving cell by itself.
6. Use one anonymous cohort alias per compatible device/carrier/band/reference configuration; the actual model version is appended. **Save paired study CSV** exports the six evaluation columns only, no location, timestamp or personal note. Compare at least two independent walks from one cohort as described in the [calibration notebook](../docs/calibration-evaluation.md). Model received power and observed RSRP are different quantities.
7. **Save notebook CSV** (separate) defaults to no exact location or timestamp. There is an explicit switch to include them; be careful where you save. Notes live in the app's protected Application Support file excluded from backup. Deletion removes the app's copy, not files already exported. No measurement uploads happen from the iPhone.

The shared export is generated by the backend. After regenerating `web/data/atlas.json`, run `python3 scripts/make_native_atlas.py` here, then check with `--check`. Do not hand-edit native receiver values.

## Distribution assets

The app target includes the 1024 px atlas mark and a required-reason API manifest for app-local UserDefaults (`CA92.1`). This manifest does not replace App Store Connect disclosures for your actual deployment. Do not reuse it to claim that a private backend or diagnostic provider retains no data. See the [release checklist](../docs/release-readiness.md#apple-signing-and-distribution).

## Native interface review

| Place | First-use path and fallback |
| --- | --- |
| Atlas | Read the synthetic power estimate, pin a reference, then choose the second receiver inside the comparison. A withheld estimate stays unavailable, not zero. The diagram has a spoken description and a heavier outline for modelled obstructions. |
| Live map | Read the regional-data notice before opening Apple Maps. Select a point (GPS is optional), then explicitly request a prediction. Results and assumptions scroll with the controls; larger text can stack the map actions. |
| Walk | Status distinguishes idle, waiting for location, recording and paused. Notes are local; an empty notebook describes both ways to add an entry. A cellular connectivity probe is optional and can be cancelled. The notebook shows its latest 20 entries; the CSV includes all of them. |
| Field note | Visible labels remain while typing. A manual RSRP note can be saved without GPS; a model snapshot and reviewed study pair are separate choices. |
| Settings | The currently saved server is distinct from the editable address. Saving validates the URL without connecting; the network and local-data explanations remain visible. |

The five tabs, atlas fixtures, calculations, permissions, storage and export schemas are unchanged. The experimental `GlassDesign.swift` components are not used by any of the five screens. Verify real GPS, cellular behavior, VoiceOver audio, and touch ergonomics on an iPhone; neither a simulator UI pass nor a syntax check validates those.
