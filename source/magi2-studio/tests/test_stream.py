import pytest

from backend.graph import Job, graph
from tools.nd_profiles import profile


@pytest.mark.parametrize(
    "size,label",
    [
        (7.5, "8 GB"),
        (12, "12 GB"),
        (16, "16 GB"),
        (24, "24 GB"),
        (32, "32 GB"),
        (48, "48 GB"),
        (60, "48 GB"),
        (80, "48 GB"),
    ],
)
def test_stream_auto_profile(size, label):
    p = profile(size, distilled=True)
    assert p["nd_profile"] == label
    assert p["env"]["MAGI2_LAYER_OFFLOAD"] == p["env"]["MAGI2_COMFY_EXACT_TIMESTEP"] == "1"
    assert ("--cpu-vae" in p["comfy_args"]) == (size <= 13.5)
    assert p["first_check"]["guidance_video"] == p["first_check"]["guidance_audio"] == 1.0
    assert "--disable-mmap" not in p["comfy_args"]


def test_stream_solver_contract():
    g = graph(Job(prompt="birds", steps=8, seconds=2), "one", "stream")
    assert g["5"]["class_type"] == "StudioPreviewEight"
    assert g["9"]["inputs"]["guider"] == ["5", 0]
    assert g["9"]["inputs"]["sampler"] == ["5", 1]
    assert g["9"]["inputs"]["sigmas"] == ["5", 2]
    assert not {"3", "6", "7"}.intersection(g)
    with pytest.raises(ValueError):
        graph(Job(prompt="birds", steps=100), "invalid", "stream")
    for n in (0, -1, 6, float("nan")):
        with pytest.raises(ValueError):
            profile(n, distilled=True)
