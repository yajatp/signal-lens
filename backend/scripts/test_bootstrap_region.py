"""Run from backend/: python -m unittest scripts.test_bootstrap_region."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.bootstrap_region import dem_samples, read_bbox


class TestBootstrapRegion(unittest.TestCase):
    def test_bad_bbox(self):
        for bad in (None, [90, 0, 91, 1], [1, 179, 2, -179], [2, 2, 1, 1],
                    [1, 1, 2, 2], [1, float("nan"), 1.001, 1.001], [1, 1.00001, 1.001, 1.001]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read_bbox(bad)

    @unittest.skipUnless(all(shutil.which(x) for x in ("gdalinfo", "gdalwarp", "gdal_translate")),
                         "GDAL CLI tools are unavailable")
    def test_entrypoint_is_keyless_and_preserves_zero_not_nodata(self):
        with tempfile.TemporaryDirectory() as td:
            t = Path(td)
            src = t / "fixture.asc"
            src.write_text(
                "ncols 3\nnrows 3\nxllcorner 0.99995\nyllcorner 0.99995\n"
                "cellsize 0.0001\nNODATA_value -9999\n"
                "0 -9999 1\n2 3 4\n5 6 7\n", encoding="ascii"
            )
            dem = t / "demo.tif"
            subprocess.run(["gdal_translate", "-q", "-of", "GTiff", "-a_srs", "EPSG:4326",
                            str(src), str(dem)], check=True)
            inputs = dict(cells=t / "cells.csv", buildings=t / "b.json", elevation=dem)
            inputs["cells"].write_text(
                "LTE,310,999,1,1,0,1.0001,1.0001,50,4,0,1,2,-100\n"
                "LTE,310,999,1,1,0,1.0001,1.0001,50,5,0,1,3,-100\n"
                "LTE,310,999,1,2,0,1.003,1.003,50,4,0,1,2,-100\n", encoding="ascii"
            )
            point_list = [(1.00003, 1.00003), (1.0001, 1.00003), (1.0001, 1.0001),
                          (1.00003, 1.0001), (1.00003, 1.00003)]
            inputs["buildings"].write_text(json.dumps({"elements": [
                {"type": "way", "id": 1, "tags": {"building": "house"},
                 "geometry": [dict(lon=x, lat=y) for x, y in point_list]}
            ]}))
            bbox = [1.0, 1.0, 1.0002, 1.0002]
            manifest = dict(schema_version=1, bbox=bbox)
            for key, name in zip(inputs, ("OpenCelliD", "OpenStreetMap", "USGS 3DEP")):
                f = inputs[key]
                manifest[key] = dict(dataset=name, source_url="https://example.invalid/synthetic-fixture",
                                     retrieved_on="2026-12-19", file=f.name,
                                     sha256=hashlib.sha256(f.read_bytes()).hexdigest())
            manifest["elevation"].update(vertical_datum="NAVD88", units="m")
            spec = t / "manifest.json"
            spec.write_text(json.dumps(manifest))
            cmd = [sys.executable, "-m", "scripts.bootstrap_region", str(spec)]
            p = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            report = json.loads(p.stdout)
            self.assertEqual((report["cells"], report["building_way_candidates"],
                              report["terrain_samples"], report["missing_terrain_samples"]), (1, 1, 8, 1))
            points = {(a, b): z for a, b, z in dem_samples(dem, read_bbox(bbox))}
            self.assertEqual(points[(1.0002, 1.)], 0)
            self.assertNotIn((1.0002, 1.0001), points)
            self.assertEqual(points[(1., 1.0002)], 7)
            # Optional integration: use ONLY a disposable initialized database.
            db_url = os.environ.get("SIGNAL_LENS_BOOTSTRAP_TEST_DATABASE_URL")
            if db_url:
                env = dict(os.environ, DATABASE_URL=db_url, REMOTE_ELEVATION_ENABLED="false")
                subprocess.run([sys.executable, "-m", "scripts.init_db"], env=env, check=True)
                for _ in range(2):
                    ap = subprocess.run(cmd + ["--apply"], capture_output=True, text=True, env=env)
                    self.assertEqual(ap.returncode, 0, ap.stderr)
                    applied = json.loads(ap.stdout)
                    self.assertEqual((applied["cells_upserted"], applied["buildings_upserted"],
                                      applied["terrain_upserted"]), (1, 1, 8))
                db_check = """
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from app.db import SessionLocal
from app.ingest.terrain import elevation_m
from app.main import app
from app.models import Building, TerrainPoint, Tower

with SessionLocal() as db:
    assert db.scalar(select(func.count()).select_from(Tower)) == 1
    assert db.scalar(select(func.count()).select_from(Building)) == 1
    assert db.scalar(select(func.count()).select_from(TerrainPoint)) == 8
    assert elevation_m(db, 1.0002, 1.) == 0
    assert elevation_m(db, 1.0002, 1.0001) is None
with TestClient(app) as client:
    result = client.get("/predict", params={"lat": 1., "lon": 1.})
    assert result.status_code == 200, result.text
    result = result.json()
    assert result["status"] == "modeled", result
    assert result["predicted_dbm"] is not None, result
"""
                pc = subprocess.run([sys.executable, "-c", db_check], capture_output=True, text=True, env=env)
                self.assertEqual(pc.returncode, 0, pc.stderr)
            # A corrupted snapshot cannot pass preflight or reach database startup.
            inputs["cells"].write_text("mutated")
            q = subprocess.run(cmd + ["--apply"], capture_output=True, text=True)
            self.assertNotEqual(q.returncode, 0)
            self.assertIn("SHA-256", q.stderr)


if __name__ == "__main__":
    unittest.main()
