"""Explainable scalar link budget shared by the live and offline adapters.

The output is modeled received power in an idealized link, not handset RSRP,
5G/LTE service status, throughput, or a calibrated estimate of actual accuracy.
"""
from math import isfinite, log2
from app.physics.path_loss import log_distance_path_loss_db

MODEL_VERSION = "SL-link/2.0"
SENSITIVITY_NOTE = ("Scenario range, not a confidence interval: vary the path-loss exponent "
                    "by ±0.4 (minimum 1) and loss per blocked roof by ±3 dB (minimum 0); "
                    "hold frequency, EIRP, terrain, geometry, and the loss cap fixed.")


def terrain_loss(intrusion_m: float) -> float:
    """Heuristic excess loss, not a solved diffraction or multipath model."""
    if not isfinite(intrusion_m):
        raise ValueError("terrain intrusion must be finite")
    return 0.0 if intrusion_m <= 0.0 else min(30.0, 6.0 + 8.0 * log2(1.0 + intrusion_m))


def evaluate_link(distance_m: float, obstruction_count: int, max_intrusion_m: float | None,
                  *, frequency_mhz: float = 1900., exponent: float = 2.9,
                  eirp_dbm: float = 58., reference_m: float = 100.,
                  loss_per_building_db: float = 13.5, cap_db: float = 40.) -> dict:
    """Return an unclipped power ledger; unknown terrain withholds the total."""
    if not all(isfinite(v) for v in (distance_m, frequency_mhz, exponent, eirp_dbm,
                                     reference_m, loss_per_building_db, cap_db)):
        raise ValueError("link assumptions must be finite")
    if min(distance_m, loss_per_building_db, cap_db) < 0 or min(frequency_mhz, exponent, reference_m) <= 0:
        raise ValueError("invalid link dimensions or loss")
    if isinstance(obstruction_count, bool) or not isinstance(obstruction_count, int) or obstruction_count < 0:
        raise ValueError("obstruction count must be a nonnegative integer")

    def distance_loss(n):
        return log_distance_path_loss_db(distance_m, frequency_mhz, n, reference_m)

    def roof_loss(per_roof):
        return min(cap_db, obstruction_count * per_roof)

    d = distance_loss(exponent)
    b = roof_loss(loss_per_building_db)
    t = None if max_intrusion_m is None else terrain_loss(max_intrusion_m)
    value = eirp_dbm - d - b - t if t is not None else None
    low = high = None
    if value is not None:
        low = eirp_dbm - distance_loss(exponent + .4) - roof_loss(loss_per_building_db + 3) - t
        high = eirp_dbm - distance_loss(min(exponent, max(1., exponent - .4))) - roof_loss(max(0., loss_per_building_db - 3)) - t
    def rounded(x):
        return round(x, 2) if x is not None else None
    return {
        "model_version": MODEL_VERSION, "power_kind": "modeled_received_power",
        "status": "modeled" if t is not None else "terrain_unknown",
        "baseline_dbm": rounded(eirp_dbm - d), "distance_loss_db": rounded(d),
        "obstruction_penalty_db": rounded(b), "terrain_penalty_db": rounded(t),
        "predicted_dbm": rounded(value), "sensitivity_low_dbm": rounded(low),
        "sensitivity_high_dbm": rounded(high), "sensitivity_note": SENSITIVITY_NOTE,
        "frequency_mhz": frequency_mhz, "path_loss_exponent": exponent,
        "assumed_eirp_dbm": eirp_dbm, "reference_distance_m": reference_m,
        "loss_per_building_db": loss_per_building_db, "building_loss_cap_db": cap_db,
    }
