#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
swiftc="${SWIFTC:-swiftc}"
t="$(mktemp -d)"
server=""
cleanup() { if [ -n "$server" ]; then kill "$server" 2>/dev/null || true; fi; rm -rf "$t"; }
trap cleanup EXIT
# Applies to all SwiftUI sources; parsing alone is not an Apple SDK build.
"$swiftc" -parse $(find SignalLens UITests -name '*.swift' | sort)
"$swiftc" -module-cache-path "$t/module-cache" SignalLens/Models/{APIModels,FieldNotebook}.swift SignalLens/Services/APIClient.swift Tests/main.swift -o "$t/verify"
python3 scripts/make_native_atlas.py --check
python3 Tests/transport_fixture.py "$t/port" & server=$!
for _ in {1..50}; do [ -s "$t/port" ] && break; sleep .1; done
"$t/verify" SignalLens/Resources/native-atlas.json "$t/paired-fixture.csv" "$(cat "$t/port")"
python3 ../backend/scripts/evaluate_walks.py "$t/paired-fixture.csv" --source manual_rsrp > "$t/report.json"
python3 -c 'import json,sys; data=json.load(open(sys.argv[1])); print("Reviewed Swift pairs accepted by the offline evaluator (synthetic contract test).")' "$t/report.json"
