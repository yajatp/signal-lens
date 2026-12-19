from pathlib import Path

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

    # Physics model defaults (documented heuristics — see spec §6)
    tower_eirp_dbm: float = 58.0        # typical macro-cell EIRP assumption
    default_frequency_mhz: float = 1900.0
    path_loss_exponent: float = 2.9     # suburban; ~2 free space, 2.7–3.5 urban
    reference_distance_m: float = 100.0
    building_obstruction_penalty_db: float = 13.5  # flat per-building penalty (spec §6.2)
    # Real NLOS excess loss saturates (diffraction over rooftops) — without a cap,
    # a long suburban path stacks 300+ dB and every prediction clamps to -140.
    obstruction_penalty_cap_db: float = 40.0
    user_height_m: float = 1.5
    default_tower_height_m: float = 30.0
    remote_elevation_enabled: bool = False   # opt in to sharing snapped points with USGS
    terrain_sample_count: int = 12      # elevation samples along the LOS path


settings = Settings()
