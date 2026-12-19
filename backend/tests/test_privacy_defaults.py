"""The public-safe demo is separate from any precise measurement store."""
from fastapi.testclient import TestClient

from app.main import app


def test_default_api_does_not_offer_measurement_collection():
    client = TestClient(app)
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/measurements").status_code == 404
    assert client.post("/measurements", json={}).status_code == 404
    assert "/measurements" not in client.get("/openapi.json").json()["paths"]
