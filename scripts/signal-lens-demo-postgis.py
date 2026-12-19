#!/usr/bin/env python3
"""Exercise the real regional PostGIS prediction path with isolated synthetic rows.

Set DATABASE_URL to a disposable database with PostGIS enabled. Tests run in
a unique uncommitted schema and roll it back. No external terrain lookups or
precise location uploads are permitted. Install backend/requirements.txt first.
"""
import os
from pathlib import Path
import sys
import uuid

if not os.environ.get("DATABASE_URL"):
    raise SystemExit("Set DATABASE_URL to a disposable PostgreSQL database with PostGIS enabled.")
os.environ["REMOTE_ELEVATION_ENABLED"] = "false"
os.environ["MEASUREMENTS_ENABLED"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session
from app import models
from app.config import settings
from app.db import Base, engine, get_db
from app.ingest.terrain import grid_key
from app.main import app
from app.physics.geo import interpolate_path

assert not settings.remote_elevation_enabled and not settings.measurements_enabled
schema = "signal_lens_qa_" + uuid.uuid4().hex
with engine.connect() as conn:
    transaction = conn.begin()
    try:
        assert conn.scalar(text("select postgis_version()"))
        conn.execute(text(f'CREATE SCHEMA {schema}'))
        conn.execute(text(f'SET LOCAL search_path = {schema}, public'))
        Base.metadata.create_all(conn, checkfirst=False)
        with Session(bind=conn) as session, TestClient(app) as client:
            def get_test_db():
                yield session
            app.dependency_overrides[get_db] = get_test_db
            def predict(lat=.1, lon=.104):
                r = client.get("/predict", params={"lat":lat, "lon":lon})
                r.raise_for_status()
                return r.json()
            pre=predict()
            assert pre["status"] == "no_tower" and pre["predicted_dbm"] is None
            assert client.get("/predict", params={"lat":91,"lon":0}).status_code==422
            assert client.get("/health").status_code==200
            assert client.post("/measurements",json={}).status_code==404

            session.execute(text("""INSERT INTO towers
               (id,radio,mcc,mnc,lac,cell_id,lat,lon,range_m,samples,updated_at,geom)
               VALUES ('synthetic-tower','LTE',1,1,1,1,.1,.1,0,0,now(),ST_SetSRID(ST_MakePoint(.1,.1),4326))"""))
            session.flush()
            unknown = predict()
            assert unknown["predicted_dbm"] is None, unknown
            # Flat ground is measured nowhere; these are authored cache fixtures.
            for la,lo in interpolate_path(.1,.104,.1,.1,max(3,settings.terrain_sample_count)):
                key=grid_key(la,lo)
                session.execute(text("""INSERT INTO terrain_points (grid_key,lat,lon,elevation_m)
                    VALUES (:k,:x,:y,100) ON CONFLICT DO NOTHING"""),dict(k=key,x=la,y=lo))
            session.flush()
            partial=predict()
            assert partial["predicted_dbm"] is None, ("missing footprints cannot establish clear LOS",partial)
            def one_roof(osm, wkt):
                session.execute(text("""INSERT INTO buildings (osm_id,height_m,height_source,building_type,geom)
                    VALUES (:oid,60,'tag','test',ST_GeomFromText(:geom,4326))"""),dict(oid=osm,geom=wkt))
                session.flush()
            # Nearby, but off path: spatial data exists and this footprint does not intersect.
            one_roof(1,'POLYGON((.101 .101,.102 .101,.102 .102,.101 .102,.101 .101))')
            clear=predict()
            assert clear["predicted_dbm"] is not None and clear["obstruction_count"]==0, clear
            one_roof(2,'POLYGON((.1019 .0999,.1022 .0999,.1022 .1001,.1019 .1001,.1019 .0999))')
            blocked=predict()
            assert blocked["obstruction_count"]==1 and blocked["terrain_penalty_db"]==0,blocked
            delta=clear["predicted_dbm"]-blocked["predicted_dbm"]
            assert abs(delta-settings.building_obstruction_penalty_db)<=.11,blocked
            assert predict()==blocked
            assert predict(.1,.1)["predicted_dbm"] is None
            print(f"PostGIS regional API passed: clear={clear['predicted_dbm']}, "
                  f"one roof={blocked['predicted_dbm']}, difference={delta:.1f} dB. "
                  "No tower, missing terrain/footprints, invalid coordinate, coincident endpoints and privacy defaults checked.")
    finally:
        app.dependency_overrides.pop(get_db,None)
        if transaction.is_active:
            transaction.rollback()
