# Release evidence | Signal Lens v2

The field atlas and the regional spatial query were exercised independently. The numbers below are **synthetic fixture checks**, not radio measurements. The two walkthroughs are recordings of the browser interface, not screenshots of a native iPhone app.

## What actually ran

| Surface | Check | Result |
|---|---|---|
| Served atlas | Fresh Chromium 145 browser context at 1280×850, touch-emulated 390×844, and 320×680; interaction and layout checks on all four views | Both named points and routes selected; range and map arrow keys and an actual emulated touchscreen tap changed selection. No document overflow at any width, runtime errors, failed asset loads, or off-origin requests. No geolocation permission was granted. |
| Offline package | Final single HTML opened as a local file with networking disabled (390 and 1360 px widths) | Explore, Compare, Walks, and Validate all opened. No HTTP(S) requests. |
| Inspector / comparison | Select the open plaza, the depot, and then the unsurveyed corner. Compare the plaza with itself and then with the depot. | −56.63 to −98.13 dBm: **−41.50 dB**. Roofs account for −27.00 dB, path distance accounts for −14.50 dB. A→A is zero. The missing-evidence point has no total. The mast is a candidate, not an identified serving cell. |
| Route explorer | Traverse the 20 m intervals on Depot walk before and after the first blocking roof; compare both ways across using their lengths | Depot's first obstructed interval is 11/26. At a −90 dBm study cutoff: Depot has 220 m below out of 520 m; the longer Park detour has 120 m below out of 760 m. This does not establish a real coverage boundary or safe route. |
| Validation notebook | Compare the UI with the generated grouped evaluation | 26 synthetic pairs, 4 held-out walks; 2 rejected rows. Pooled mean absolute error is 3.87 → 2.73 dB. Ridge worsens (1.88 → 6.28 dB). The held-out walk never contributes to its training offset. |
| Regional API / spatial database | FastAPI TestClient with **real PostgreSQL 17.12 and PostGIS 3.5.2**, isolated synthetic records, provider lookups and writes disabled by default | Nearby but off-path polygon: −38.83 dBm. Add one on-path 60 m roof: −52.33 dBm. Exactly one roof intersects, with 13.5 dB loss at fixed receiver and mast. Repeated requests match; no tower, missing terrain, absent building evidence or coincident endpoints do not produce a total. Invalid latitude returns 422; default measurement POST returns 404. |
| Regression suite | Python 3.12 backend unit/fixture tests and short regional integration script | 52 tests passed. Propagation, atlas conservation, grouped evaluation, privacy defaults and failure states exercised. The regional test uses a separate, rolled-back schema. |

The native suite also passed **21 portable Swift core and loopback transport checks** in cloud Linux. That is evidence for shared model, persistence and transport logic, not for a SwiftUI/MapKit build against an Apple SDK.

## Reproduce

From the repository root:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
(cd backend && python -m pytest tests -q && python -m scripts.build_atlas --check)
python backend/scripts/evaluate_walks.py --output /tmp/sl-check.json
cmp /tmp/sl-check.json web/data/calibration.json

# Real browser, without keys, accounts or external tiles:
pip install playwright
python -m playwright install chromium
python scripts/build_portable_atlas.py /tmp/Signal-Lens-Atlas.html
python scripts/signal-lens-demo.py --check-only --out /tmp/sl-qa --offline-html /tmp/Signal-Lens-Atlas.html
```

To record the real tours, remove `--check-only`; install ffmpeg with libass/libx264 support and ffprobe first. Each silent H.264 recording includes a caption strip below the unmodified viewport; the pointer highlight is added for legibility. Full-stream decoding and contact sheet generation are part of the harness. Reported video frame rate is an **encoding property**, not an app benchmark.

For the optional real-database regression, create a **disposable local database**, enable the PostGIS extension, set `DATABASE_URL` to its SQLAlchemy PostgreSQL/psycopg connection URL, and run `python scripts/signal-lens-demo-postgis.py`. The test needs schema-creation privileges. It never imports public tower records, looks up elevations on the network, or uploads observations.

## Limits

- Mobile sizes are browser emulation in cloud Chromium. They are not Safari, GPS, cellular modem, MapKit, or physical iPhone tests. See the iOS guide for native contract tests and launch gates.
- The spatial integration is a real database test of invented geometry, not a check of the live tower, footprint or terrain feeds. No API keys, private tracks, carrier records or actual RSRP readings were used.
- No live-data geographic accuracy, iOS signing, battery life, beta distribution, production hosting, or App Store release is established here. Those require additional evidence.
