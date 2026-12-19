# Signal Lens field atlas
Run from the repository root with `python3 -m http.server 8765 --bind 127.0.0.1 --directory web`, then open http://127.0.0.1:8765/. No packages, API keys or geolocation required. A packaged offline copy can embed both data blocks in scripts named `atlas-data` and `calibration-data` (type application/json), followed by viz.js and app.js in order.

Explore a named grid point, click the oblique map or use the arrow keys while the map is focused. Compare uses the selected A/B target; Walks snaps to a marked route interval. The signal-field overlay can be turned off to see the footprints, ridge, transmitter and line of sight. Validate shows a **separate synthetic** held-out-walk experiment. For real local validation data use the repository’s offline evaluation CLI, not the browser dataset.

All map geometry and displayed model outputs are based on the finite, deterministic local fixture. Nothing here measures a phone, identifies a serving cell, uploads coordinates, or establishes field accuracy. See the repository’s PRD and model notes for limits.
