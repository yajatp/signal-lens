# Regional model data, without live lookups

The browser atlas is invented and needs **none** of this. Use this workflow to run the separate regional FastAPI/PostGIS model from locally obtained snapshots. The importer performs no provider requests and does not need provider keys. It neither provisions a service nor publishes your files.

## 1. Choose a modest study area

Use coordinates in **south, west, north, east** order with at most four decimal places. Start with a neighborhood, including surrounding terrain, buildings, and plausible cell candidates. Test points near its center: a link crossing the downloaded boundary may lack data, and absence of imported data is not evidence that a link is clear. A nominal 0.0001° cache grid varies in metre spacing with latitude. Large areas are rejected above 1.5 million grid points; this is not a national importer.

Use a separate PostGIS database for each study area, or one clean database for a geographically contiguous region. The loader upserts matching IDs/grid cells but never deletes existing records. An existing database can contain stale/other-region data. Current API footprints are a local-data heuristic, not a completeness certificate at the import edge. Do not infer coverage near or outside an extract boundary.

## 2. Obtain the inputs

Keep inputs and the manifest outside tracked paths (for example, `backend/data/cache/my-region/`, ignored by Git). These are the supported formats:

| Input | Source and preparation | What it is not |
|---|---|---|
| Cell estimates | Local [OpenCelliD dataset CSV](https://docs.opencellid.org/docs/downloads/overview), optionally gzip-compressed. Keep the [documented column order](https://wiki.opencellid.org/docs/downloads/database-format); the published header is optional. If you concatenate compatible extracts, preserve complete rows. | A ground-truthed antenna location, its transmit parameters, your serving cell, or a carrier footprint. Community-derived positions and coverage vary. |
| Building ways | Local OpenStreetMap [Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API) JSON with `out tags geom` from a legitimately obtained extract. For a small one-off area, an example query is below. Larger work should use a suitable regional extract/offline Overpass rather than repeated queries against shared infrastructure. | A complete building survey. Only closed, single-ring building ways are imported. Relation/multipolygon-only buildings, holes, malformed polygons, and some height detail are excluded. Missing height tags use inferred/default metres. |
| Ground elevation | Local self-contained [USGS 3DEP 1/3 arc-second DEM](https://data.usgs.gov/datacatalog/data/USGS%3A3a81321b-c153-416f-98b7-cc8e5f0e17c3) GeoTIFF (roughly 10 m sampling). Confirm the dataset metadata says **NAVD88 metres**; this is not valid for all locations/datasets. Preserve nodata. If more than one tile is needed, create a local single-band GeoTIFF mosaic in a common datum before importing. | Surface/roof elevations, or a verified elevation at every point. The loader samples the native DEM with nearest-neighbor resampling onto WGS84 cache keys, does not transform the vertical datum, and leaves nodata cells absent. |

Small Overpass output shape (fill in decimal bbox corners; save a complete successful JSON result):

```text
[out:json][timeout:30];
way["building"](SOUTH,WEST,NORTH,EAST);
out tags geom;
```

Keep the data licenses distinct from the code. If redistributing or displaying data, review each provider's terms and applicable notice/share-alike requirements first: [OpenCelliD attribution and CC BY-SA 4.0](https://wiki.opencellid.org/docs/downloads/attribution), [OpenStreetMap contributors and ODbL](https://www.openstreetmap.org/copyright), and [USGS 3DEP public-domain collection metadata](https://data.usgs.gov/datacatalog/data/USGS%3A3a81321b-c153-416f-98b7-cc8e5f0e17c3). A source link is not blanket permission to publish a combined database. Signal Lens ships no provider extracts.

## 3. Verify your bundle, then load deliberately

Record names, official source pages, retrieval dates, and SHA-256 digests of the **local files as loaded** (hash a compressed file if that is the input). Use `shasum -a 256 file` on macOS or `sha256sum file` on Linux. The digest confirms integrity against your manifest, not publisher authenticity. Use only inputs you trust. Do not include tokens or necessarily share your manifest; keep it with the database and upstream DEM metadata to record the vintage of your inputs. Example manifest schema (replace every placeholder with your actual information):

```json
{
  "schema_version": 1,
  "bbox": [33.095, -96.68, 33.115, -96.655],
  "cells": {
    "dataset": "OpenCelliD", "file": "cells.csv.gz",
    "source_url": "https://docs.opencellid.org/docs/downloads/overview",
    "retrieved_on": "YYYY-MM-DD", "sha256": "64 lowercase hex characters"
  },
  "buildings": {
    "dataset": "OpenStreetMap", "file": "building-ways.json",
    "source_url": "https://www.openstreetmap.org/copyright",
    "retrieved_on": "YYYY-MM-DD", "sha256": "64 lowercase hex characters"
  },
  "elevation": {
    "dataset": "USGS 3DEP", "file": "terrain.tif", "units": "m", "vertical_datum": "NAVD88",
    "source_url": "https://data.usgs.gov/datacatalog/data/USGS%3A3a81321b-c153-416f-98b7-cc8e5f0e17c3",
    "retrieved_on": "YYYY-MM-DD", "sha256": "64 lowercase hex characters"
  }
}
```

Run inside `backend/`. Dry-run needs Python 3.12+ and GDAL command-line tools (3.4+; `gdalinfo`, `gdalwarp`, `gdal_translate` on PATH), but no Python packages or database. For `--apply`, install the standard backend dependencies, initialize a separate database using `scripts.init_db`, and confirm its `DATABASE_URL` before writing. Use a protected local backend, not an externally reachable service.

```bash
# Validates local file digests, candidate counts, grid alignment and missing DEM samples.
python -m scripts.bootstrap_region data/cache/my-region/bundle.json

# Run against the intended, initialized PostGIS database. Writes one transaction.
python -m scripts.bootstrap_region data/cache/my-region/bundle.json --apply

REMOTE_ELEVATION_ENABLED=false python -m uvicorn app.main:app --host 127.0.0.1 --no-access-log
curl -fsS 'http://127.0.0.1:8000/predict?lat=33.105&lon=-96.667'
```

Compare dry-run and applied counts. Dry-run checks building records structurally; `--apply` also skips geometrically invalid rings and reports their count. If the extract is too sparse, get a better snapshot rather than filling unknown terrain with zeros. A true zero-metre elevation is valid; nodata is not. The loader writes versioned cache keys so unverified zero values from older DB caches are never promoted. Retain the manifest and report locally; per-sample provenance is not stored in the API schema.

The API's candidate comes from the imported inventory, not the actual cell serving the phone. Geometry, ground height, and antenna assumptions remain approximate. If evidence is missing the API can withhold a total. Verify the modeled baseline and its evidence fields before running a local walk; do not use this to make coverage or safety claims.

## Reproduce the synthetic importer check

From `backend/`, run `python -m unittest scripts.test_bootstrap_region -v`. The test creates a tiny synthetic CSV, building response and GeoTIFF; it verifies alignment, zero versus nodata, bbox filtering, and that a digest mismatch stops an import. It skips the raster check if GDAL is missing.

To also check the transaction and API end to end, set `SIGNAL_LENS_BOOTSTRAP_TEST_DATABASE_URL` to a **new disposable PostGIS database** before running that test. It initializes the schema, loads the fixture twice, checks there are no duplicate rows, and verifies that a local `/predict` request uses the cached elevations. Do not point the test at a database you use.
