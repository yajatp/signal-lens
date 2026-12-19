# Signal Lens v2 | Minimum viable release
This is the acceptance contract, **not a record of tests that passed**. The [PRD](PRD-v2.md) explains the product and exclusions. Build the smallest complete journey: predict a point, compare the view from just around the corner, then test how much evidence supports the explanation.

| Surface | Must ship | Acceptance check |
|---|---|---|
| First run | Keyless, bounded synthetic scenario; obvious next action, provenance and units | Start using the documented command without a data-provider credential or PostGIS for the demo. Open the local entry point in a fresh browser. |
| Physics/service | Existing regional architecture retained; demo uses actual propagation code, not prerecorded arbitrary predictions | Repeat a fixture request. Results are deterministic. With the same unrounded quantities, baseline − building loss − terrain loss equals output to displayed precision. Handle a bad coordinate/invalid point explicitly. |
| Compare | Clear and obstructed selections, candidate tower, component breakdown, signed A→B difference | Clear path and blocked path differ as explained. A→A changes nothing. Component differences add to prediction difference within rounding tolerance. No implied real-world improvement. |
| Route | Navigable path/point sequence, associated chart or profile and current estimate | Traverse at least three positions including a transition into obstruction; selected point and number agree. Try keyboard/touch-sized viewport. |
| Native | Keep Map, Walk Test and Calibrate usable; disambiguate prediction, manual dBm, and connectivity observations | Exercise what the installed toolchain supports. If no Xcode/iPhone is available, report it, do not substitute browser results for an iOS pass. |
| Data science | Reproducible offline grouped evaluation with credential-free synthetic fixture; optional local CSV input | Hold out entire walks. Compare raw and train-only offset predictions, show MAE and signed bias, counts and exclusions. Reject invalid inputs, never admit a throughput proxy as RSRP, label fixture results as method checks only. |
| Packaging | Run instructions, fixture and model limitations, test results, and actual demonstration recordings | Clean-start walkthrough of the user entry point; reviewed recording of the actual interface. Clearly name untested integrations. No public deployment or private data in source or media. |

## Concrete demo scripts
**Walk around the obstruction:** open the fixture, inspect the clear point, switch to the obstructed point, read the dB contribution, then follow the localized dip on its route. The takeaway is geometric explanation, not cellular bars or a carrier comparison.
**Evidence rather than a coverage claim:** inspect one paired example and the observation source; run the offline evaluation, compare held-out error for raw versus corrected results and identify the number of independent walks. Point to the limitations before discussing improvement.

## Real-world go/no-go gates
Not automatic deliverables of a cloud-only build: install the native app on a compatible iPhone, run a private backend, collect consented independent walks with manual readings and document device/carrier/band/timing, confirm tower-data rights and attribution, then review error by walk against the uncorrected baseline. Locations without verified data must remain visibly unknown. Absolute accuracy, serving-tower identity, physical device battery/frame rate, production security and App Store launch remain separate decisions. No user should be asked to share raw GPS tracks to try the demo.
