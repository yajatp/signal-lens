"""The public-safe demo is separate from any precise measurement store."""
from fastapi.testclient import TestClient

from app.main import app


def test_default_api_does_not_offer_measurement_collection():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/measurements").status_code == 404
    assert client.post("/measurements", json={}).status_code == 404
    assert "/measurements" not in client.get("/openapi.json").json()["paths"]


def test_measurements_require_explicit_switch_and_strong_separate_token():
    from app.config import Settings
    from app.main import create_app

    for values in (
        {"measurements_enabled": True},
        {"measurements_enabled": True, "measurements_token": "short"},
        {"measurements_enabled": False, "measurements_token": "A"*43},
        {"measurements_enabled": True, "measurements_token": "Z"*42 + " "},
    ):
        client = TestClient(create_app(Settings(_env_file=None, **values)))
        assert client.get("/measurements").status_code == 404
        assert client.post("/measurements", json={}).status_code == 404


def test_private_reader_and_writer_require_bearer():
    from unittest.mock import MagicMock
    from app.config import Settings
    from app.db import get_db
    from app.main import create_app

    token = "a"*32 + "b"
    private_app = create_app(Settings(_env_file=None, measurements_enabled=True, measurements_token=token))
    db = MagicMock()
    db.execute.return_value.scalars.return_value = []
    private_app.dependency_overrides[get_db] = lambda: db
    client = TestClient(private_app)
    body = {"lat":0, "lon":0, "source":"walk_test"}
    for headers in ({}, {"Authorization": "Bearer " + "b"*33}):
        assert client.get("/measurements", headers=headers).status_code == 401
        assert client.post("/measurements", headers=headers, json=body).status_code == 401
    db.execute.assert_not_called()
    db.add.assert_not_called()

    res = client.get("/measurements", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200 and res.json() == []
    assert res.headers["Cache-Control"] == "no-store"
    assert res.headers["Referrer-Policy"] == "no-referrer"


def test_invalid_sensitive_inputs_are_not_reflected():
    client = TestClient(app)
    for path in ("/predict?lat=NaN&lon=-96.645837", "/towers?lat=91.12123&lon=-96.645837",
                 "/predict?lat=1&lon=Infinity", "/predict?lat=1&lon=2&height_m=Infinity"):
        res = client.get(path)
        assert res.status_code == 422
        assert res.json() == {"detail": "Invalid request parameters."}
        assert res.headers["Cache-Control"] == "no-store"


def test_db_unavailable_response_keeps_config_and_coordinates_private(caplog):
    from sqlalchemy.exc import OperationalError
    from app.config import Settings
    from app.db import get_db
    from app.main import create_app

    local_app = create_app(Settings(_env_file=None, measurements_enabled=False))
    def unavailable_db():
        raise OperationalError("SENSITIVE QUERY 32.1234", {}, RuntimeError("db_password"))
    local_app.dependency_overrides[get_db] = unavailable_db
    result = TestClient(local_app).get("/predict?lat=0&lon=0")
    assert result.status_code == 503
    assert result.json() == {"detail": "Regional data storage unavailable."}
    assert "db_password" not in caplog.text and "32.1234" not in caplog.text
