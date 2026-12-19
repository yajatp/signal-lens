"""Offline grouped evaluation. No network, location or database access.

Run from repository root: python3 backend/scripts/evaluate_walks.py --help
"""
import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
import math
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "data" / "calibration" / "synthetic_walks.csv"
COLUMNS = ("sample_id", "walk_id", "cohort", "source", "predicted_dbm", "reference_dbm")
SOURCES = ("synthetic", "manual_rsrp")


@dataclass(frozen=True)
class Pair:
    walk: str
    prediction: float
    reference: float


def read_pairs(reader, source):
    if source not in SOURCES:
        raise ValueError("Choose synthetic or manual_rsrp; probes are not RF measurements.")
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("Missing or duplicate CSV column names.")
    missing = [field for field in COLUMNS if field not in reader.fieldnames]
    if missing:
        raise ValueError("Missing required CSV columns: " + ", ".join(missing))
    accepted, rejected, seen, cohorts = [], Counter(), set(), set()
    for row in reader:
        if None in row:
            raise ValueError("Malformed CSV: too many values in a row.")
        if (row["source"] or "").strip() != source:
            rejected["not_selected_source"] += 1
            continue
        sid, walk, cohort = [(row[key] or "").strip() for key in COLUMNS[:3]]
        if not sid or not walk or not cohort:
            rejected["missing_id_or_cohort"] += 1
            continue
        if sid in seen:
            raise ValueError("Duplicate sample_id among selected-source rows; deduplicate before evaluation.")
        seen.add(sid)
        try:
            p, y = [float(row[c]) for c in ("predicted_dbm", "reference_dbm")]
        except (TypeError, ValueError):
            rejected["missing_or_invalid_power"] += 1
            continue
        # Explicit input scope, not a detection threshold or a radio specification.
        if not all(math.isfinite(x) and -200 <= x <= -1 for x in (p, y)):
            rejected["invalid_dbm_range"] += 1
            continue
        cohorts.add(cohort)
        accepted.append(Pair(walk, p, y))
    if len(cohorts) > 1:
        raise ValueError("Incompatible cohorts. Filter to one device/radio/band/reference/model configuration.")
    return accepted, rejected


def scores(errors):
    return {"mae_db": round(mean(abs(e) for e in errors), 4),
            "bias_db": round(mean(errors), 4)}


def evaluate(reader, source="synthetic"):
    pairs, rejected = read_pairs(reader, source)
    groups = defaultdict(list)
    for pair in pairs:
        groups[pair.walk].append(pair)
    if len(groups) < 2:
        raise ValueError("Need at least two distinct eligible walk IDs; cannot estimate held-out error.")
    walks, all_raw, all_corrected = [], [], []
    for i, (hold, held_rows) in enumerate(sorted(groups.items()), 1):
        train = [p for p in pairs if p.walk != hold]
        adjustment = median(p.reference - p.prediction for p in train)
        raw = [p.prediction - p.reference for p in held_rows]
        corrected = [error + adjustment for error in raw]
        walks.append({"walk_id": hold if source == "synthetic" else f"walk-{i:02d}",
                      "n_train": len(train), "n_test": len(held_rows),
                      "offset_db": round(adjustment, 4), "raw": scores(raw),
                      "corrected": scores(corrected)})
        all_raw.extend(raw)
        all_corrected.extend(corrected)
    result = {"schema_version": 1, "source": source, "method": "leave-one-walk-out",
              "units": "dB", "accepted_rows": len(pairs), "excluded_rows": sum(rejected.values()),
              "exclusions": dict(sorted(rejected.items())), "walk_count": len(walks),
              "raw": scores(all_raw), "corrected": scores(all_corrected), "walks": walks,
              "walks_with_lower_mae": sum(w["corrected"]["mae_db"] < w["raw"]["mae_db"] for w in walks),
              "caveat": ("Synthetic method check, not measured network performance. The reference labels are constructed."
                         if source == "synthetic" else
                         "Manual labels, not verified serving-cell identity. This tests an offset within the supplied cohort, not coverage in other areas.")}
    if source == "synthetic":
        e = pairs[0]
        result["example"] = {"walk_id": e.walk, "predicted_dbm": e.prediction,
                             "reference_dbm": e.reference, "source": source}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", nargs="?", default=FIXTURE, type=Path)
    parser.add_argument("--source", choices=SOURCES, default="synthetic")
    parser.add_argument("--output", type=Path, help="Otherwise write the report to stdout.")
    args = parser.parse_args(argv)
    try:
        with args.csv_file.open(encoding="utf-8-sig", newline="") as file:
            report = evaluate(csv.DictReader(file), args.source)
        text = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        if args.output:
            output = args.output.resolve()
            if args.source == "manual_rsrp" and (ROOT / "web").resolve() in output.parents:
                raise ValueError("Save private field reports outside the shipped web demo.")
            if output == args.csv_file.resolve():
                raise ValueError("The report cannot overwrite its input CSV.")
            args.output.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
    except (ValueError, csv.Error, OSError) as exc:
        parser.exit(2, f"Evaluation unavailable: {exc}\n")


if __name__ == "__main__":
    main()
