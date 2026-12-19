"""OpenCelliD tower ingestion.

The getInArea endpoint caps results per request, so a bbox is tiled into a
grid and each tile fetched separately, then upserted by composite cell id.
"""

import logging
from datetime import datetime, timezone
from math import ceil, isfinite

import httpx
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Tower

log = logging.getLogger(__name__)

API_URL = "https://opencellid.org/cell/getInArea"
PER_REQUEST_LIMIT = 50
# Provider allows at most 4 km² per bbox. 0.0175° square is <4 km² even near
# the equator (increased precision and actual spatial coverage are separate).
TILE_DEG = 0.0175
MAX_TILES = 256


class ProviderError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def quiet_http_logging() -> None:
    # The providers put credentials/coordinates in URLs; INFO request logging
    # must not copy those into the terminal or release logs.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def check_bbox(lat_min: float, lon_min: float, lat_max: float, lon_max: float) -> None:
    if not (-80 <= lat_min < lat_max <= 84 and -180 <= lon_min < lon_max <= 180
            and lat_max - lat_min <= 2 and lon_max - lon_min <= 2):
        raise ValueError("Expected an ordered regional bounding box (up to two degrees per side).")


def fetch_tile(client: httpx.Client, lat_min, lon_min, lat_max, lon_max) -> list[dict]:
    quiet_http_logging()
    if not settings.opencellid_api_key.strip():
        raise RuntimeError("OPENCELLID_API_KEY is not set.")
    try:
        resp = client.get(API_URL, params={
            "key": settings.opencellid_api_key,
            "BBOX": f"{lat_min},{lon_min},{lat_max},{lon_max}",
            "format": "json",
            "limit": PER_REQUEST_LIMIT,
        })
        resp.raise_for_status()
        data = resp.json()
    except httpx.HTTPStatusError as error:
        status = error.response.status_code
        raise ProviderError(f"OpenCelliD request failed (HTTP {status}).", status) from None
    except (httpx.HTTPError, ValueError):
        raise ProviderError("OpenCelliD request failed or returned an unreadable response.") from None
    if not isinstance(data, dict) or data.get("error") or not isinstance(data.get("cells"), list):
        raise ProviderError("OpenCelliD returned an unsuccessful or malformed response.")
    return data["cells"]


def upsert_cells(db: Session, cells: list[dict]) -> int:
    count = 0
    for c in cells:
        try:
            mcc, mnc, lac, cell = (int(c[k]) for k in ("mcc", "mnc", "lac", "cellid"))
            cell_id = f"{mcc}-{mnc}-{lac}-{cell}"
            lat, lon = float(c["lat"]), float(c["lon"])
            range_m, samples = float(c.get("range") or 0), int(c.get("samples") or 0)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180 and isfinite(range_m)
                    and 0 <= mcc <= 999 and 0 <= mnc <= 999 and 0 <= samples <= 2147483647
                    and 0 <= lac <= (1 << 63) - 1 and 0 <= cell <= (1 << 63)-1 and range_m >= 0):
                continue
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            continue
        stmt = pg_insert(Tower).values(
            id=cell_id,
            radio=str(c.get("radio", "unknown")),
            mcc=mcc, mnc=mnc, lac=lac, cell_id=cell,
            lat=lat, lon=lon,
            range_m=range_m,
            samples=samples,
            updated_at=datetime.now(timezone.utc),
            geom=func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326),
        ).on_conflict_do_update(
            index_elements=[Tower.id],
            set_={
                "lat": lat, "lon": lon,
                "range_m": range_m,
                "samples": samples,
                "updated_at": datetime.now(timezone.utc),
                "geom": func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326),
            },
        )
        db.execute(stmt)
        count += 1
    db.commit()
    return count


def ingest_bbox(db: Session, lat_min: float, lon_min: float, lat_max: float, lon_max: float) -> int:
    """Tile the bbox and ingest every tile. Returns number of cells upserted."""
    if not settings.opencellid_api_key.strip():
        raise RuntimeError("OPENCELLID_API_KEY is not set (backend/.env)")
    check_bbox(lat_min, lon_min, lat_max, lon_max)
    rows = ceil((lat_max - lat_min) / TILE_DEG)
    cols = ceil((lon_max - lon_min) / TILE_DEG)
    if rows * cols > MAX_TILES:
        raise ValueError("Too many provider requests; prefer a local regional export.")
    total = failed = saturated = 0
    with httpx.Client(timeout=30, trust_env=False) as client:
        for y in range(rows):
            for x in range(cols):
                tile = (lat_min + y*TILE_DEG, lon_min + x*TILE_DEG,
                        min(lat_min + (y+1)*TILE_DEG, lat_max), min(lon_min + (x+1)*TILE_DEG, lon_max))
                if tile[0] >= tile[2] or tile[1] >= tile[3]:
                    continue
                try:
                    cells = fetch_tile(client, *tile)
                except ProviderError as error:
                    if error.status in {401, 403, 429}:
                        raise ProviderError(f"{error} Stopped tile import; {total} rows already processed.",
                                            error.status) from None
                    log.warning("%s Tile skipped.", error)
                    failed += 1
                    continue
                if len(cells) >= PER_REQUEST_LIMIT:
                    saturated += 1
                total += upsert_cells(db, cells)
    if saturated:
        log.warning("%d tiles reached the provider cap; imported cell inventory may be incomplete.", saturated)
    if failed:
        raise RuntimeError(f"Tile import incomplete: {failed} requests failed; {total} rows processed from other tiles.")
    return total
