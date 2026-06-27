from __future__ import annotations

import math


MIN_FRAMES = 4
MAX_FRAMES = 196
FRAME_MS = 50


def duration_to_frames(duration_ms: float) -> tuple[int, int]:
    """Convert milliseconds to nearest valid MoMask frame count."""
    if not math.isfinite(duration_ms):
        raise ValueError("duration_ms must be finite")
    requested_frames = math.floor((duration_ms + 25) / FRAME_MS)
    rounded_frames = math.floor((requested_frames + 2) / 4) * 4
    frames = min(MAX_FRAMES, max(MIN_FRAMES, rounded_frames))
    return frames, frames * FRAME_MS

