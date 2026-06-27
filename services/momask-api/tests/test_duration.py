from __future__ import annotations

from momask_api.duration import duration_to_frames


def test_duration_to_frames_rounds_to_nearest_four_frame_unit() -> None:
    assert duration_to_frames(300) == (8, 400)
    assert duration_to_frames(1000) == (20, 1000)
    assert duration_to_frames(1100) == (24, 1200)
    assert duration_to_frames(1234) == (24, 1200)


def test_duration_to_frames_clamps_to_supported_range() -> None:
    assert duration_to_frames(-1000) == (4, 200)
    assert duration_to_frames(1) == (4, 200)
    assert duration_to_frames(10000) == (196, 9800)

