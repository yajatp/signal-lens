"""Regional, evidence-aware link estimate; no device radio or serving-cell access."""
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.ingest.terrain import elevations_m, grid_key
from app.models import Tower
from app.physics import geo, los, terrain
from app.physics.budget import MODEL_VERSION, evaluate_link


@dataclass
class ObstructionDetail:
    osm_id: int
    building_type: str
    height_m: float
    height_source: str
    clearance_m: float


@dataclass
class Prediction:
    lat: float
    lon: float
    tower_id: str | None = None
    tower_lat: float | None = None
    tower_lon: float | None = None
    tower_distance_m: float | None = None
    baseline_dbm: float | None = None
    obstruction_count: int = 0
    obstruction_penalty_db: float = 0.
    terrain_penalty_db: float = 0.  # v1 field: applied loss, not proof of known terrain
    terrain_max_intrusion_m: float = 0.
    predicted_dbm: float | None = None
    obstructions: list[ObstructionDetail] = field(default_factory=list)
    explanation: str = ""
    model_version: str = MODEL_VERSION
    status: str = "no_tower"
    buildings_checked: int | None = None
    terrain_samples_available: int = 0
    terrain_samples_required: int = 0
    link_budget: dict | None = None
    evidence: list[str] = field(default_factory=list)


def nearest_towers(db: Session, lat: float, lon: float, limit: int = 5) -> list[Tower]:
    point = func.Geography(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326))
    cell = func.Geography(Tower.geom)
    stmt = (select(Tower).where(func.ST_DWithin(cell, point, 50000))
            .order_by(func.ST_Distance(cell, point), Tower.id).limit(limit))
    return list(db.execute(stmt).scalars())


def predict(db: Session, lat: float, lon: float, height_m: float | None = None) -> Prediction:
    user_height = settings.user_height_m if height_m is None else height_m
    out = Prediction(lat, lon)
    towers = nearest_towers(db, lat, lon, limit=1)
    if not towers:
        out.explanation = "No mapped tower within 50 km. This is missing data, not evidence of no service."
        out.evidence = ["No candidate transmitter available."]
        return out
    tower = towers[0]
    dist = geo.distance_m(lat, lon, tower.lat, tower.lon)
    out.tower_id, out.tower_lat, out.tower_lon = tower.id, tower.lat, tower.lon
    out.tower_distance_m = round(dist, 1)
    out.evidence.extend([
        "Nearest imported cell within 50 km, not the known serving cell.",
        f"Assumed {settings.default_frequency_mhz:g} MHz, {settings.tower_eirp_dbm:g} dBm EIRP, "
        f"{settings.default_tower_height_m:g} m tower and {user_height:g} m receiver height.",
        "Idealized received power, not measured RSRP. Antenna pattern, interference and indoor loss are not modeled."
    ])

    def budget(count, intrusion):
        return evaluate_link(dist, count, intrusion, frequency_mhz=settings.default_frequency_mhz,
                             exponent=settings.path_loss_exponent, eirp_dbm=settings.tower_eirp_dbm,
                             reference_m=settings.reference_distance_m,
                             loss_per_building_db=settings.building_obstruction_penalty_db,
                             cap_db=settings.obstruction_penalty_cap_db)

    if not (-80 <= lat <= 84 and -80 <= tower.lat <= 84) or abs(lon-tower.lon) > 180 or dist < 1.:
        out.status = "geometry_unknown"
        out.explanation = "The mapped path is outside the supported regional geometry or its endpoints coincide."
        return out

    points = geo.interpolate_path(lat, lon, tower.lat, tower.lon, max(3, settings.terrain_sample_count))
    elev = elevations_m(db, points)
    keys = [grid_key(*point) for point in points]
    out.terrain_samples_required = len(keys)
    out.terrain_samples_available = sum(k in elev for k in keys)
    ground_a, ground_b = elev.get(keys[0]), elev.get(keys[-1])
    intr = None
    if ground_a is not None and ground_b is not None:
        hits = los.find_obstructions(db, lat, lon, tower.lat, tower.lon, ground_a, ground_b,
                                     user_height, settings.default_tower_height_m)
        out.buildings_checked = hits.checked_buildings if hits.has_local_footprints else None
        out.obstruction_count = hits.count
        out.obstructions = [ObstructionDetail(o.osm_id, o.building_type, o.height_m,
                                               o.height_source, round(o.clearance_m, 1))
                            for o in hits.obstructions]
        if hits.has_local_footprints:
            out.evidence.append(f"{hits.count} blocking roofs among {hits.checked_buildings} mapped footprint candidates; "
                                "height tags, inferred heights and missing footprints can change the result.")
        else:
            out.evidence.append("No mapped footprints within 1 km of the path; building loss is unknown.")
    else:
        out.evidence.append("Roof intersections not evaluated: endpoint ground heights unavailable.")
    if out.terrain_samples_available == len(keys):
        profile = terrain.profile_path(lambda la, lo: elev[grid_key(la, lo)], lat, lon, tower.lat,
            tower.lon, ground_a, ground_b, user_height, settings.default_tower_height_m, len(points))
        intr = profile.max_intrusion_m
        out.terrain_max_intrusion_m = round(intr, 2)
    out.evidence.append(f"{out.terrain_samples_available}/{len(keys)} terrain samples available. "
        + ("Provider lookups enabled on this backend." if settings.remote_elevation_enabled else
           "Cache only; this request does not send coordinates to the elevation provider."))
    b = budget(out.obstruction_count, intr)
    # A zero applied loss on the legacy field is not a verified clear route.
    if out.buildings_checked is None:
        b['obstruction_penalty_db'] = None
        if intr is not None:
            b.update(status="geometry_unknown", predicted_dbm=None, sensitivity_low_dbm=None, sensitivity_high_dbm=None)
    out.link_budget = b
    out.status, out.baseline_dbm = b['status'], b['baseline_dbm']
    out.obstruction_penalty_db = b['obstruction_penalty_db'] or 0.
    out.terrain_penalty_db = b['terrain_penalty_db'] or 0.
    out.predicted_dbm = b['predicted_dbm']
    if intr is None:
        out.explanation = "Terrain evidence is incomplete. Distance baseline only; no total power estimate."
    elif out.buildings_checked is None:
        out.explanation = "Local building data are unavailable. The total is withheld, not treated as an unobstructed link."
    else:
        out.explanation = (f"Candidate tower {dist/1000:.2f} km away. "
                           f"{out.obstruction_count} blocking mapped roofs; "
                           f"{out.terrain_penalty_db:g} dB sampled terrain loss. "
                           "Unmapped obstructions may be present.")
    return out
