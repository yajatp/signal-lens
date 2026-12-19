"""USGS EPQS lookup. Cache-only unless explicitly enabled on a private backend.
A cached v1 zero could mean a failed lookup; never reuse it as evidence. True
sea-level values from a successful v2 lookup are usable and persist normally.
"""
import logging
import math
from concurrent.futures import ThreadPoolExecutor

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import TerrainPoint

log = logging.getLogger(__name__)
EPQS_URL = "https://epqs.nationalmap.gov/v1/json"


def _grid_key(lat: float, lon: float) -> tuple[str, float, float]:
    glat, glon = round(lat, 4) or 0., round(lon, 4) or 0.
    return f"v2:{glat}:{glon}", glat, glon


def grid_key(lat: float, lon: float) -> str:
    return _grid_key(lat, lon)[0]


def _valid(value) -> float | None:
    try:
        if isinstance(value, bool):
            return None
        h = float(value)
        return h if math.isfinite(h) and -1000 < h < 9000 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _fetch_epqs(lat: float, lon: float) -> float | None:
    try:
        resp = httpx.get(EPQS_URL, params={"x": lon, "y": lat, "units": "Meters",
                         "wkid": 4326, "includeDate": "false"}, timeout=8, trust_env=False)
        resp.raise_for_status()
        body = resp.json()
        return _valid(body.get("value")) if isinstance(body, dict) else None
    except (httpx.HTTPError, ValueError):
        # Do not include lat, lon or a URL carrying them in the application log.
        log.warning("Elevation provider unavailable; samples withheld")
        return None


def elevations_m(db: Session, points: list[tuple[float, float]]) -> dict[str, float]:
    """Only known elevations are returned. Failed/missing samples are omitted."""
    keys = [_grid_key(lat, lon) for lat, lon in points]
    keyed = {k: (la, lo) for k, la, lo in keys}
    if not keyed:
        return {}
    rows = db.execute(select(TerrainPoint).where(TerrainPoint.grid_key.in_(
        list(keyed) + [k[3:] for k in keyed]))).scalars()
    cached = {}
    for row in rows:
        value = _valid(row.elevation_m)
        if value is None:
            continue
        if row.grid_key.startswith("v2:"):
            cached[row.grid_key] = value
        elif value != 0.:
            cached.setdefault("v2:" + row.grid_key, value)
    missing = [k for k in keyed if k not in cached]
    if missing and settings.remote_elevation_enabled:
        with ThreadPoolExecutor(max_workers=min(len(missing), 8)) as pool:
            fetched = list(pool.map(lambda k: _fetch_epqs(*keyed[k]), missing))
        additions = []
        for key, elev in zip(missing, fetched):
            if elev is not None:
                glat, glon = keyed[key]
                additions.append(TerrainPoint(grid_key=key, lat=glat, lon=glon, elevation_m=elev))
                cached[key] = elev
        # Isolate cache writes from any caller transaction. Concurrent inserts
        # are harmless; the fetched results remain valid for this response.
        if additions:
            try:
                with db.begin_nested():
                    db.add_all(additions)
                    db.flush()
                db.commit()
            except IntegrityError:
                pass
    return cached


def elevation_m(db: Session, lat: float, lon: float) -> float | None:
    return elevations_m(db, [(lat, lon)]).get(grid_key(lat, lon))
