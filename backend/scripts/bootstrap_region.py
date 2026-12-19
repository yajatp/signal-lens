"""Check or import a bounded local radio-model data bundle. Never downloads data."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import re
import subprocess
import tempfile
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlsplit

SCALE = 10_000
MAX_GRID_POINTS = 1_500_000
NODATA = -9999
FIELDS = ("radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "range",
          "samples", "changeable", "created", "updated", "averageSignal")
SOURCES = {
    "cells": "OpenCelliD",
    "buildings": "OpenStreetMap",
    "elevation": "USGS 3DEP",
}


def read_bbox(values):
    if not isinstance(values, list) or len(values) != 4:
        raise ValueError("bbox must contain south, west, north and east")
    try:
        indices = [Decimal(str(x)) * SCALE for x in values]
        if any(not i.is_finite() or i != i.to_integral_value() for i in indices):
            raise ValueError("bbox coordinates must have at most four decimal places")
        s, w, n, e = map(int, indices)
    except (InvalidOperation, OverflowError):
        raise ValueError("bbox coordinates must be finite numbers") from None
    if not (-80 * SCALE <= s < n <= 84 * SCALE and -180 * SCALE < w < e < 180 * SCALE
            and e - w <= 2 * SCALE):
        raise ValueError("use a local bbox in supported latitudes (-80 to 84), away from the date line")
    if (n - s + 1) * (e - w + 1) > MAX_GRID_POINTS:
        raise ValueError(f"bbox would exceed {MAX_GRID_POINTS:,} terrain samples; choose a smaller study area")
    return s, w, n, e


def verify_inputs(manifest):
    m = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(m, dict) or m.get("schema_version") != 1:
        raise ValueError("a bootstrap manifest requires schema_version 1")
    bbox = read_bbox(m.get("bbox"))
    paths = {}
    for name, dataset in SOURCES.items():
        item = m.get(name)
        if not isinstance(item, dict) or item.get("dataset") != dataset:
            raise ValueError(f"{name}.dataset must be {dataset!r}")
        try:
            url = urlsplit(item["source_url"])
            if url.scheme != "https" or not url.hostname or url.query or url.username or url.password:
                raise ValueError
            date.fromisoformat(item["retrieved_on"])
            value = item["sha256"]
            if not re.fullmatch("[0-9a-f]{64}", value):
                raise ValueError
            p = (manifest.parent / item["file"]).resolve(strict=True)
            if not p.is_file():
                raise ValueError
        except (KeyError, TypeError, ValueError, OSError):
            raise ValueError(f"{name} needs a local file, lowercase SHA-256, retrieval date and credential-free HTTPS source") from None
        with p.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != value:
                raise ValueError(f"{name} file does not match the manifest SHA-256")
        paths[name] = p
    if m["elevation"].get("vertical_datum") != "NAVD88" or m["elevation"].get("units") != "m":
        raise ValueError("use a USGS 3DEP bare-earth DEM confirmed to be NAVD88 in metres")
    return bbox, paths, m


def cells(path, bbox):
    s, w, n, e = (i / SCALE for i in bbox)
    results, bad = {}, 0
    reader_open = gzip.open if path.name.lower().endswith(".gz") else open
    with reader_open(path, "rt", encoding="utf-8-sig", newline="") as f:
        for r in csv.reader(f):
            if tuple(r) == FIELDS:
                continue  # Allow an unmodified export or one with the official header.
            try:
                if len(r) != len(FIELDS):
                    raise ValueError
                row = dict(zip(FIELDS, r))
                lat, lon = float(row["lat"]), float(row["lon"])
                if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
                    raise ValueError
                if not (s <= lat <= n and w <= lon <= e):
                    continue
                mcc, mnc, lac, cell = (int(row[k]) for k in ("mcc", "net", "area", "cell"))
                rng, samples = float(row["range"]), int(row["samples"])
                updated = datetime.fromtimestamp(int(row["updated"]), timezone.utc)
                radio = row["radio"]
                if (not re.fullmatch("[A-Za-z0-9_-]{1,16}", radio) or not math.isfinite(rng)
                        or not (0 <= rng and 0 <= samples < 2**31 and 0 < mcc < 1000
                                and 0 <= mnc < 2**31 and 0 <= lac < 2**63 and 0 <= cell < 2**63)):
                    raise ValueError
            except (TypeError, ValueError, OverflowError, OSError):
                bad += 1
                continue
            key = f"{mcc}-{mnc}-{lac}-{cell}"
            record = dict(id=key, radio=radio, mcc=mcc, mnc=mnc, lac=lac, cell_id=cell,
                          lat=lat, lon=lon, range_m=rng, samples=samples, updated_at=updated,
                          geom=f"SRID=4326;POINT({lon} {lat})")
            previous = results.get(key)
            if previous is None or (updated, samples, radio, lat, lon, rng) > tuple(
                previous[k] for k in ("updated_at", "samples", "radio", "lat", "lon", "range_m")
            ):
                results[key] = record
    return results, bad


def buildings(path, bbox):
    s, w, n, e = (i / SCALE for i in bbox)
    data = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(data, dict) or data.get("remark") or not isinstance(data.get("elements"), list)):
        raise ValueError("expected a complete Overpass JSON response with elements and no server remark")
    results, dropped = {}, Counter()
    for el in data["elements"]:
        if not isinstance(el, dict) or el.get("type") != "way" or not isinstance(el.get("tags"), dict):
            dropped["not_building_way"] += 1
            continue
        tags = el["tags"]
        if tags.get("building") in (None, "", "no"):
            dropped["not_building_way"] += 1
            continue
        try:
            points = [(float(p["lon"]), float(p["lat"])) for p in el["geometry"]]
            if (len(points) < 4 or points[0] != points[-1] or len(set(points)) < 3
                    or not all(-180 <= x <= 180 and -90 <= y <= 90 for x, y in points)):
                raise ValueError
            x, y = zip(*points)
            if max(x) - min(x) > 2 or max(y) - min(y) > 2:
                raise ValueError
            if max(x) < w or min(x) > e or max(y) < s or min(y) > n:
                continue
            ident = el["id"]
            if type(ident) is not int or not 0 < ident < 2**31 or ident in results:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            dropped["malformed_or_duplicate_way"] += 1
            continue
        results[ident] = dict(osm_id=ident, tags=tags, points=points)
    return results, dict(sorted(dropped.items()))


def _gdal(*args):
    env = dict(os.environ, PROJ_NETWORK="OFF", GDAL_PAM_ENABLED="NO",
                GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR")
    try:
        p = subprocess.run(args, env=env, text=True, capture_output=True, timeout=180, check=True)
    except FileNotFoundError:
        raise ValueError("GDAL command-line tools required (gdalinfo, gdalwarp, gdal_translate)") from None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        raise ValueError(f"{args[0]} could not process the local DEM") from None
    return p.stdout


def dem_samples(path, bbox):
    with path.open("rb") as f:
        if f.read(4) not in (b"II*\0", b"MM\0*", b"II+\0", b"MM\0+"):
            raise ValueError("terrain file must be a self-contained local GeoTIFF, not a virtual or remote raster")
    info = json.loads(_gdal("gdalinfo", "-json", str(path)))
    if (info.get("driverShortName") != "GTiff" or not info.get("coordinateSystem")
            or len(info.get("bands", [])) != 1 or not info.get("geoTransform")
            or info["bands"][0].get("unit", "").lower() not in ("", "m", "metre", "meter")
            or info["bands"][0].get("scale", 1) != 1 or info["bands"][0].get("offset", 0) != 0):
        raise ValueError("DEM must be a georeferenced single-band GeoTIFF with raw elevations in metres")
    s, w, n, e = bbox
    cols, rows = e - w + 1, n - s + 1
    # Pixel centers are the exact 0.0001-degree cache points. The edges are half a cell wider.
    edges = [f"{k / SCALE:.5f}" for k in (w - .5, s - .5, e + .5, n + .5)]
    with tempfile.TemporaryDirectory(prefix="signal-dem-") as temp:
        warped = Path(temp) / "warped.tif"
        samples = Path(temp) / "samples.xyz"
        _gdal("gdalwarp", "-q", "-of", "GTiff", "-t_srs", "EPSG:4326", "-te", *edges,
              "-ts", str(cols), str(rows), "-r", "near", "-novshift",
              "-ot", "Float32", "-dstnodata", str(NODATA), str(path), str(warped))
        _gdal("gdal_translate", "-q", "-of", "XYZ", str(warped), str(samples))
        with samples.open(encoding="ascii") as f:
            count = 0
            for count, row in enumerate(f, 1):
                lon, lat, elevation = map(float, row.split())
                la, lo = n - (count-1) // cols, w + (count-1) % cols
                if la < s or abs(lat - la / SCALE) > 1e-7 or abs(lon - lo / SCALE) > 1e-7:
                    raise ValueError("DEM alignment does not match the backend cache")
                if math.isfinite(elevation) and -1000 < elevation < 9000:
                    yield la / SCALE, lo / SCALE, elevation
            if count != cols * rows:
                raise ValueError("DEM grid could not be validated")


def apply(cell_rows, building_rows, dem_path, bbox):
    from itertools import islice

    from shapely.geometry import Polygon
    from sqlalchemy.dialects.postgresql import insert
    from app.db import SessionLocal
    from app.ingest.osm_buildings import parse_height
    from app.ingest.terrain import grid_key
    from app.models import Building, TerrainPoint, Tower

    prepared = []
    invalid = 0
    for ident, b in sorted(building_rows.items()):
        polygon = Polygon(b["points"])
        if not polygon.is_valid or polygon.area == 0:
            invalid += 1
            continue
        tags = b["tags"]
        try:
            h, source = parse_height(tags)
        except (ValueError, TypeError):
            h, source = 6., "default"
        if not math.isfinite(h) or h <= 0:
            h, source = 6., "default"
        prepared.append(dict(osm_id=ident, height_m=h, height_source=source,
                             building_type=str(tags["building"]), geom=f"SRID=4326;{polygon.wkt}"))
    if not prepared:
        raise ValueError("no valid building rings; import not started")

    def upsert(db, model, key, inputs):
        inp = iter(inputs)
        count = 0
        for chunk in iter(lambda: list(islice(inp, 1500)), []):
            stmt = insert(model)
            fields = {k: stmt.excluded[k] for k in chunk[0] if k != key}
            db.execute(stmt.on_conflict_do_update(index_elements=[key], set_=fields), chunk)
            count += len(chunk)
        return count

    with SessionLocal.begin() as db:
        c = upsert(db, Tower, "id", (cell_rows[k] for k in sorted(cell_rows)))
        b = upsert(db, Building, "osm_id", prepared)
        t = upsert(db, TerrainPoint, "grid_key", (
            dict(grid_key=grid_key(lat, lon), lat=lat, lon=lon, elevation_m=h)
            for lat, lon, h in dem_samples(dem_path, bbox)
        ))
        if t == 0:
            raise ValueError("no usable elevation samples; transaction rolled back")
    return dict(cells_upserted=c, buildings_upserted=b, terrain_upserted=t, invalid_rings_skipped=invalid)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--apply", action="store_true", help="upsert into the configured PostGIS database")
    args = p.parse_args()
    try:
        bbox, paths, manifest = verify_inputs(args.manifest)
        cs, bad_cs = cells(paths["cells"], bbox)
        bs, skipped_bs = buildings(paths["buildings"], bbox)
        s, w, n, e = bbox
        report = {
            "mode": "apply" if args.apply else "dry-run; no database writes",
            "bbox": [x / SCALE for x in bbox],
            "cells": len(cs), "malformed_cells_skipped": bad_cs,
            "building_way_candidates": len(bs), "skipped_building_records": skipped_bs,
            "possible_terrain_samples": (n-s+1)*(e-w+1),
            "sources": {k: {f: manifest[k][f] for f in ("source_url", "retrieved_on", "sha256")} for k in SOURCES},
            "note": "Imported geometry supports modeled power only; not serving cell or coverage evidence.",
        }
        terrain = sum(1 for _ in dem_samples(paths["elevation"], bbox))
        report.update(terrain_samples=terrain, missing_terrain_samples=report["possible_terrain_samples"]-terrain)
        if not cs or not bs or not terrain:
            raise ValueError("bundle must cover the bbox with candidate cells, building ways and some known terrain")
        if args.apply:
            report.update(apply(cs, bs, paths["elevation"], bbox))
    except (ValueError, OSError, csv.Error, ImportError) as exc:
        p.exit(2, f"Bootstrap stopped: {exc}\n")
    print(json.dumps(report, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
