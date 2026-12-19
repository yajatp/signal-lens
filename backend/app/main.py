import logging

from fastapi import FastAPI

from app.config import settings
from app.routers import measurements, predict, towers

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="Signal Lens API",
    description="Obstruction-aware RF signal prediction: physics-based path loss "
    "+ 3D building LOS ray tracing + terrain shadowing.",
    version="0.2.0",
)

app.include_router(predict.router)
app.include_router(towers.router)
if settings.measurements_enabled:
    app.include_router(measurements.router)


@app.get("/health")
def health():
    return {"status": "ok"}
