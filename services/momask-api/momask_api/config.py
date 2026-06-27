from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
VENDOR_MOMASK_DIR = ROOT_DIR / "momask_api" / "vendor" / "momask_codes"


def _env_str(name: str, default: str) -> str:
    return os.getenv(name, default)


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    return int(raw)


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    return float(raw)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    root_dir: Path = ROOT_DIR
    vendor_momask_dir: Path = VENDOR_MOMASK_DIR
    cache_dir: Path = ROOT_DIR / "cache"
    models_dir: Path = ROOT_DIR / "cache" / "models"
    tmp_root: Path = Path("/tmp/momask-api")
    model_zip_path: Path | None = Path(os.environ["MOMASK_MODEL_ZIP_PATH"]) if os.getenv("MOMASK_MODEL_ZIP_PATH") else None

    device: str = _env_str("MOMASK_DEVICE", "cpu")
    log_level: str = _env_str("MOMASK_LOG_LEVEL", "INFO")

    generation_timeout_sec: int = _env_int("MOMASK_GENERATION_TIMEOUT_SEC", 120)
    model_lock_timeout_sec: int = _env_int("MOMASK_MODEL_LOCK_TIMEOUT_SEC", 600)
    model_lock_stale_sec: int = _env_int("MOMASK_MODEL_LOCK_STALE_SEC", 3600)

    default_seed: int = _env_int("MOMASK_DEFAULT_SEED", 10107)
    time_steps: int = _env_int("MOMASK_TIME_STEPS", 18)
    cond_scale: float = _env_float("MOMASK_COND_SCALE", 4.0)
    temperature: float = _env_float("MOMASK_TEMPERATURE", 1.0)
    topkr: float = _env_float("MOMASK_TOPKR", 0.9)
    gumbel_sample: bool = _env_bool("MOMASK_GUMBEL_SAMPLE", False)
    residual_temperature: float = _env_float("MOMASK_RESIDUAL_TEMPERATURE", 1.0)
    residual_cond_scale: float = _env_float("MOMASK_RESIDUAL_COND_SCALE", 5.0)


def get_settings() -> Settings:
    return Settings()
