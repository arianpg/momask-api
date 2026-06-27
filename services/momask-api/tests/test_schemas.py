from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from momask_api.schemas import GenerateRequest


def test_generate_request_trims_prompt() -> None:
    request = GenerateRequest(prompt="  walk forward\n", duration_ms=300)

    assert request.prompt == "walk forward"


@pytest.mark.parametrize(
    "payload",
    [
        {"prompt": "walk", "duration_ms": "300"},
        {"prompt": "walk", "duration_ms": math.nan},
        {"prompt": "walk", "duration_ms": 300, "output_type": "bvh"},
        {"prompt": "walk", "duration_ms": 300, "topkr": 1.0},
        {"prompt": "   ", "duration_ms": 300},
    ],
)
def test_generate_request_rejects_invalid_payload(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        GenerateRequest(**payload)

