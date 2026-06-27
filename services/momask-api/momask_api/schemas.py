from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


MAX_UINT32 = 4_294_967_295


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: str = Field(min_length=1, max_length=512)
    duration_ms: int | float
    seed: int | None = Field(default=None, ge=0, le=MAX_UINT32)
    random_seed: bool = False
    foot_ik: bool = True
    time_steps: int | None = Field(default=None, ge=1, le=100)
    cond_scale: int | float | None = Field(default=None, ge=0.0, le=20.0)
    temperature: int | float | None = Field(default=None, ge=0.01, le=10.0)
    topkr: int | float | None = Field(default=None, ge=0.0, le=0.99)
    gumbel_sample: bool | None = None
    residual_temperature: int | float | None = Field(default=None, ge=0.01, le=10.0)
    residual_cond_scale: int | float | None = Field(default=None, ge=0.0, le=20.0)

    @field_validator("prompt")
    @classmethod
    def normalize_prompt(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("prompt must not be empty after trimming.")
        if len(normalized) > 512:
            raise ValueError("prompt must be 512 characters or less after trimming.")
        return normalized

    @field_validator("duration_ms")
    @classmethod
    def validate_duration(cls, value: int | float) -> float:
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise ValueError("duration_ms must be a finite number.")
        return float(value)

    @field_validator(
        "cond_scale",
        "temperature",
        "topkr",
        "residual_temperature",
        "residual_cond_scale",
    )
    @classmethod
    def validate_finite_optional_float(cls, value: int | float | None) -> float | None:
        if value is not None and not math.isfinite(float(value)):
            raise ValueError("value must be finite.")
        return float(value) if value is not None else None


class ReadyResponse(BaseModel):
    status: str
    device: str | None = None
    models_dir: str | None = None
    cache_dir: str | None = None
    models_loaded: bool = False
    reason: str | None = None


def validation_details(errors: list[dict[str, Any]]) -> list[dict[str, str]]:
    details: list[dict[str, str]] = []
    for error in errors:
        loc = ".".join(str(part) for part in error.get("loc", []) if part != "body")
        details.append(
            {
                "field": loc or None,
                "message": str(error.get("msg", "Invalid value.")),
            }
        )
    return details
