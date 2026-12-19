"""Print the reproducible *synthetic* CSV fixture; no real walks or observations."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.physics.path_loss import received_power_dbm, clamp_rsrp


def write_fixture(stream):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["sample_id", "walk_id", "cohort", "source", "predicted_dbm", "reference_dbm"])
    # Distinct simulated walks. Deliberately include a reversed offset (a counterexample).
    groups = [("arcade", -6, 8), ("courtyard", -4, 7), ("terrace", -3, 6), ("ridge", 2, 5)]
    noise = [-0.8, 0.5, 1.5, -1.1, 0.1, -0.4, 1.2, -0.4]
    seq = 0
    for group_idx, (walk, shift, steps) in enumerate(groups):
        for j in range(steps):
            seq += 1
            distance = 1250 + 100 * j + 80 * group_idx
            rooftops = 1 if 2 <= j <= 4 else 0
            ridge = 2.5 if (walk == "ridge" and j >= 2) else 0.0
            p = round(clamp_rsrp(received_power_dbm(distance, 1900, 2.9, 58) - 13.5 * rooftops - ridge), 1)
            y = round(p + shift + noise[(j + group_idx) % len(noise)], 1)
            writer.writerow([f"f{seq:03d}", walk, "demo-lte-1900-v1", "synthetic", p, y])
    writer.writerow(["qc01", "arcade", "demo-lte-1900-v1", "probe", "-82", ""])
    writer.writerow(["qc02", "arcade", "demo-lte-1900-v1", "synthetic", "-82", ""])


if __name__ == "__main__":
    write_fixture(sys.stdout)
