from pathlib import Path

import pytest

from tools.exposure import Exposure, inspect


def test_dark_light_and_partial_fade():
    e = Exposure()
    with pytest.raises(ValueError):
        e.result()
    e.count(100, 500, 96, 0)
    assert e.result()["review_flag"] == "near_black"
    e.count(100, 20000, 0, 0)
    assert e.result()["review_flag"] is None
    assert e.result()["fraction_below_16"] == 0.48
    w = Exposure()
    w.count(100, 25000, 0, 98)
    assert w.result()["review_flag"] == "near_white"
    with pytest.raises(ValueError):
        w.count(1, 10, 1, 1)


def test_archived_pilot_is_flagged():
    pytest.importorskip("av")
    pytest.importorskip("numpy")
    media = Path(__file__).resolve().parents[3] / "evidence/pro-pilot/media"
    if not media.is_dir():
        pytest.skip("Archive is only included in the full checkout")
    result = inspect(next(media.glob("*.mp4")))
    assert result["sha256"] == "45fd4ce39b613f13f4d30d18f80ade5cbb0b1777f56d435627152bcd446f5718"
    assert result["frames"] == 125
    assert result["review_flag"] == "near_black"
    assert result["mean_gray"] < 4 and result["fraction_below_16"] > 0.95
