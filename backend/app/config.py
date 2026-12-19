import re
from pathlib import Path

from pydantic import Field, SecretStr

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://localhost/signal_lens"
    opencellid_api_key: str = ""
    measurements_enabled: bool = False  # Precise location storage is opt-in for private research.
    measurements_token: SecretStr = SecretStr("")

    # Finite physical/configuration bounds prevent invalid budgets and unbounded work.
    tower_eirp_dbm: float = Field(default=58.0, ge=-100, le=100)
    default_frequency_mhz: float = Field(default=1900.0, ge=1, le=100000)
    path_loss_exponent: float = Field(default=2.9, ge=1, le=10)
    reference_distance_m: float = Field(default=100.0, ge=1, le=10000)
    building_obstruction_penalty_db: float = Field(default=13.5, ge=0, le=100)
    obstruction_penalty_cap_db: float = Field(default=40.0, ge=0, le=200)
    user_height_m: float = Field(default=1.5, ge=0, le=500)
    default_tower_height_m: float = Field(default=30.0, gt=0, le=1000)
    remote_elevation_enabled: bool = False  # Opt in to sharing snapped points with USGS.
    terrain_sample_count: int = Field(default=12, ge=3, le=32)

    def private_measurement_token(self) -> bytes | None:
        """Require a separately configured URL-safe token before mounting routes."""
        value = self.measurements_token.get_secret_value()
        if self.measurements_enabled and re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value):
            return value.encode("ascii")
        return None


settings = Settings()
