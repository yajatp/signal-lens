"""Provider adapters do not make credentialed requests in tests."""
import gzip
from unittest.mock import MagicMock
import traceback

import httpx
import pytest

from app.config import settings
from app.ingest import opencellid, osm_buildings
from scripts import bulk_import_towers


def test_tile_error_not_credential_bearing(monkeypatch, caplog):
    secret = "fixture-secret-not-a-real-credential"
    monkeypatch.setattr(settings, "opencellid_api_key", secret)
    with httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(429))) as client:
        with pytest.raises(opencellid.ProviderError) as fail:
            opencellid.fetch_tile(client, 33, -96, 33.01, -95.99)
    assert fail.value.status == 429 and "429" in str(fail.value)
    assert secret not in "".join(traceback.format_exception(fail.value))
    assert secret not in caplog.text


def test_quota_failure_stops_remaining_requests(monkeypatch):
    monkeypatch.setattr(settings, "opencellid_api_key", "fixture")
    fetch = MagicMock(side_effect=opencellid.ProviderError("Quota exceeded.", 429))
    monkeypatch.setattr(opencellid, "fetch_tile", fetch)
    with pytest.raises(opencellid.ProviderError, match="Stopped tile import"):
        opencellid.ingest_bbox(MagicMock(), 33.08, -96.75, 33.25, -96.55)
    fetch.assert_called_once()


def test_invalid_box_and_missing_key_stop_before_network(monkeypatch):
    fetch = MagicMock(side_effect=AssertionError("unexpected provider call"))
    monkeypatch.setattr(opencellid, "fetch_tile", fetch)
    monkeypatch.setattr(settings, "opencellid_api_key", "")
    with pytest.raises(RuntimeError, match="not set"):
        opencellid.ingest_bbox(MagicMock(), 33, -96, 33.01, -95.99)
    monkeypatch.setattr(settings, "opencellid_api_key", "fixture")
    with pytest.raises(ValueError):
        opencellid.ingest_bbox(MagicMock(), 33, -96, 34, -95)
    with pytest.raises(ValueError):
        opencellid.ingest_bbox(MagicMock(), 33, -96, float("inf"), -95)
    fetch.assert_not_called()


def test_unsupported_records_do_not_become_provider_evidence():
    db = MagicMock()
    base = {"mcc":310,"mnc":10,"lac":1,"cellid":2,"lat":33.1,"lon":-96.5}
    samples = [dict(base, lat=float("nan")),dict(base, lon=400),dict(base, lac=10**25),
               dict(base, samples=-5),dict(base, range=float("inf")), None]
    assert opencellid.upsert_cells(db, samples) == 0
    db.execute.assert_not_called()
    assert osm_buildings.parse_height({"height":"1..4","building:levels":"2"}) == (6., "levels")
    assert osm_buildings.parse_height({"height":"0","building:levels":"Infinity","building":"house"}) == (5., "default")


def test_bulk_legacy_import_filters_only_its_region(tmp_path):
    path = tmp_path / "cells.csv.gz"
    with gzip.open(path, "wt") as f:
        f.write("LTE,310,1,1,2,, -96.6,33.2,600,4,1,1,1,0\n")
        f.write("LTE,310,1,1,3,, -120,33.2,600,4,1,1,1,0\n")
        f.write("LTE,310,1,1,4,,nan,33.2,600,4,1,1,1,0\n")
    assert [r["cell"] for r in bulk_import_towers.parse_csv(path)] == ["2"]


def test_config_rejects_nonfinite_calibration_or_unbounded_sampling():
    from pydantic import ValidationError
    from app.config import Settings
    for setting in ({"path_loss_exponent":float("nan")}, {"terrain_sample_count":33},
                    {"reference_distance_m":0}, {"default_frequency_mhz":float("inf")}):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **setting)
