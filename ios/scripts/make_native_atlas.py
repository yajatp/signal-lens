"""Extract landmark receivers from the common modeled export (never recalculate in Swift)."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT = ROOT / "ios/SignalLens/Resources/native-atlas.json"

def project(src):
    scenario = src["scenario"]
    selected = {l["sample_id"] for l in scenario["landmarks"]}
    sample_fields = ("id", "x_m", "y_m", "tower_id", "tower_distance_m", "obstruction_count",
                     "obstruction_ids", "baseline_dbm", "obstruction_penalty_db","terrain_penalty_db",
                     "predicted_dbm", "sensitivity_low_dbm", "sensitivity_high_dbm")
    samples = [{key:s.get(key) for key in sample_fields} for s in src["samples"] if s["id"] in selected]
    if len(selected) != len(samples):
        raise ValueError("atlas missing landmark receiver")
    return {"schema_version":src["schema_version"],"scenario":{k:scenario[k] for k in
          ["id","title","bounds","towers","buildings","landmarks"]},"samples":samples,
          "provenance":"Bundled landmark subset of the deterministic web/data/atlas.json synthetic export."}

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,default=ROOT/"web/data/atlas.json")
    parser.add_argument("--output",type=Path,default=DEFAULT_OUT)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    content=json.dumps(project(json.loads(args.input.read_text())),indent=2,ensure_ascii=False)+"\n"
    if args.check:
        if args.output.read_text() != content: raise SystemExit("Native atlas is stale; regenerate it.")
    else:
        args.output.write_text(content)
