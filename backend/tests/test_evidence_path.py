"""End-to-end HTTP contract with synthetic geographic rows. No provider or DB needed."""
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from shapely.geometry import LineString, box

from app.config import settings
from app.db import get_db
from app.ingest import terrain as source
from app.physics import engine, geo, los
from app.physics.budget import evaluate_link
from app.routers.predict import router

def test_unclipped_and_conservative():
    # At 10 m with high assumed EIRP an RSRP display clamp would break this arithmetic.
    clear = evaluate_link(10, 0, 0)
    roofs = evaluate_link(10, 1, 0)
    assert clear["predicted_dbm"] > -44.
    assert clear["predicted_dbm"] - roofs["predicted_dbm"] == pytest.approx(13.5)
    known = evaluate_link(1000, 3, 12)
    assert known["obstruction_penalty_db"] == 40
    assert known["predicted_dbm"] == pytest.approx(known["baseline_dbm"] - 40 - known["terrain_penalty_db"], abs=.011)
    assert known["sensitivity_low_dbm"] < known["predicted_dbm"] < known["sensitivity_high_dbm"]
    assert "not a confidence" in known["sensitivity_note"]


@pytest.mark.parametrize("args", [(-1, 0, 0), (20, -1, 0), (1, True, 0), (float("nan"), 0, 0), (200, 0, float("inf"))])
def test_reject_invalid(args):
    with pytest.raises(ValueError):
        evaluate_link(*args)


def test_missing_terrain_never_equals_flat():
    x = evaluate_link(800, 2, None)
    assert x["status"] == "terrain_unknown" and x["obstruction_penalty_db"] == 27
    assert x["terrain_penalty_db"] is x["predicted_dbm"] is x["sensitivity_low_dbm"] is None


def test_los_edge_interior_vs_tangent():
    # Wide roof intersects a rising path only on its first part. Midpoint-only test misses it.
    path = LineString([(0,0), (100,0)])
    args = dict(path_utm=path, user_ground_m=0, user_height_m=1, tower_ground_m=0, tower_height_m=30)
    yes, _, _ = los.check_building_obstruction(box(10,-4,80,4), 6, 0, **args)
    no, _, _ = los.check_building_obstruction(box(10,0,80,4), 30, 0, **args)
    assert yes and not no
    assert len(geo.interpolate_path(30,-96,31,-96,2)) == 2
    assert geo.utm_epsg_for(180., 0.) == 32660


@pytest.fixture
def client(monkeypatch):
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = lambda: object()
    monkeypatch.setattr(settings, "remote_elevation_enabled", False)
    monkeypatch.setattr(settings, "terrain_sample_count", 5)
    return TestClient(app)


def stub_tower(monkeypatch, tower=True):
    monkeypatch.setattr(engine, "nearest_towers", lambda *a, **k:
                         [SimpleNamespace(id="S1", lat=32.02, lon=-96.)] if tower else [])


@pytest.mark.parametrize("mode,status", [("flat","modeled"), ("no_endpoint","terrain_unknown"), ("partial","terrain_unknown"), ("no_roofs","geometry_unknown")])
def test_live_endpoint_evidence(client, monkeypatch, mode, status):
    stub_tower(monkeypatch)
    def elevations(db, pts):
        skip = {"partial":{2}, "no_endpoint":{0}}.get(mode, set())
        return {source.grid_key(*p): 0.0 for i,p in enumerate(pts) if i not in skip}
    monkeypatch.setattr(engine, "elevations_m", elevations)
    def roof(*a, **k):
        assert mode != "no_endpoint"
        return los.LosResult([], 0, mode != "no_roofs")
    monkeypatch.setattr(los, "find_obstructions", roof)
    response = client.get("/predict", params={"lat":32., "lon":-96.})
    assert response.status_code == 200
    body = response.json(); ledger = body["link_budget"]
    assert body["status"] == ledger["status"] == status
    assert "Cache only" in " ".join(body["evidence"])
    assert body["tower_id"] == "S1" and body["terrain_samples_required"] == 5
    assert body["terrain_samples_available"] == (4 if mode in {"no_endpoint","partial"} else 5)
    assert (body["predicted_dbm"] is None) == (mode != "flat")
    assert body["terrain_penalty_db"] == 0  # old numerical field only
    assert (ledger["terrain_penalty_db"] is None) == (mode in {"no_endpoint","partial"})
    assert (ledger["obstruction_penalty_db"] is None) == (mode in {"no_endpoint","no_roofs"})
    assert (body["buildings_checked"] is None) == (mode in {"no_endpoint","no_roofs"})


def test_http_missing_tower_and_invalid_coordinates(client, monkeypatch):
    stub_tower(monkeypatch, tower=False)
    j = client.get("/predict?lat=32&lon=-96").json()
    assert j["status"] == "no_tower" and j["predicted_dbm"] is j["link_budget"] is None
    assert client.get("/predict?lat=91&lon=0").status_code == 422


def test_coincident_candidate_withholds(client, monkeypatch):
    stub_tower(monkeypatch)
    j = client.get("/predict?lat=32.02&lon=-96").json()
    assert j["status"] == "geometry_unknown" and j["predicted_dbm"] is None


def test_no_remote_until_opted_in_legacy_zero_not_known(monkeypatch):
    db = MagicMock(); key = source.grid_key(32., -96.)
    db.execute.return_value.scalars.return_value = [SimpleNamespace(grid_key=key[3:], elevation_m=0.)]
    monkeypatch.setattr(settings, "remote_elevation_enabled", False)
    fetch=MagicMock(side_effect=AssertionError("no phone coordinates may be sent by default"))
    monkeypatch.setattr(source, "_fetch_epqs", fetch)
    assert source.elevations_m(db, [(32., -96.)]) == {}
    fetch.assert_not_called()
    db.execute.return_value.scalars.return_value = [SimpleNamespace(grid_key=key, elevation_m=0.)]
    assert source.elevations_m(db, [(32., -96.)]) == {key: 0.}


def test_opted_in_failure_not_cached(monkeypatch):
    db=MagicMock(); db.execute.return_value.scalars.return_value = []
    monkeypatch.setattr(settings, "remote_elevation_enabled", True)
    monkeypatch.setattr(source, "_fetch_epqs", lambda *a: None)
    assert not source.elevations_m(db, [(32.,-96.)])
    db.add_all.assert_not_called(); db.commit.assert_not_called()


@pytest.mark.parametrize("value,expected", [("0",0.),("-11",-11.),("-1000000",None),("NaN",None),(None,None),(True,None)])
def test_epqs_zero_sentinel_distinction(monkeypatch, value, expected):
    response=MagicMock();response.json.return_value={"value":value}
    monkeypatch.setattr(httpx, "get", lambda *a, **k: response)
    assert source._fetch_epqs(32., -96.) == expected
