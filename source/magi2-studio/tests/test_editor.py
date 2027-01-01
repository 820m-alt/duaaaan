"""Round-trip the two editing views without allocating GPU memory."""

import uuid
from itertools import product

import pytest

from backend.editor import Drafts, editable
from backend.graph import Job, graph


@pytest.mark.parametrize("edition", ["pro", "lite", "stream", "int8", "fitq"])
@pytest.mark.parametrize(
    "image,aspect,preset",
    list(product([None, "tea.png"], ["wide", "tall"], ["draft", "standard", "refine"])),
)
def test_native_transfer(edition, image, aspect, preset):
    j = Job(
        prompt="一杯茶",
        negative="水印",
        image=image,
        aspect=aspect,
        preset=preset,
        seconds=10 if edition == "pro" else 2.5,
        steps=8 if edition == "stream" else 27,
        seed=12081990,
        guidance_video=4.1,
        guidance_audio=6.7,
    )
    g = graph(j, "check", edition)
    data = editable(j, g, edition)
    nodes = {str(n["id"]): n for n in data["nodes"]}
    assert set(nodes) == set(g)
    assert uuid.UUID(data["id"])
    assert len({x[0] for x in data["links"]}) == len(data["links"])
    recovered = {}
    for link, source, out, target, pin, kind in data["links"]:
        assert link in nodes[str(source)]["outputs"][out]["links"]
        port = nodes[str(target)]["inputs"][pin]
        assert port["link"] == link
        recovered[str(target), port["name"]] = [str(source), out]
        assert nodes[str(source)]["order"] < nodes[str(target)]["order"]
    assert recovered == {
        (key, k): v for key, row in g.items() for k, v in row["inputs"].items() if isinstance(v, list)
    }
    assert nodes["8"]["widgets_values"][0] == j.seed
    assert nodes["2"]["widgets_values"][0] == j.prompt
    assert nodes["4"]["widgets_values"][:2] == list(j.base_size())
    if image:
        assert nodes["21"]["widgets_values"][0] == j.image
    if edition != "stream":
        assert nodes["5"]["widgets_values"][:2] == [4.1, 6.7]
        assert 27 in nodes["6"]["widgets_values"]
    if preset == "refine":
        assert nodes["16"]["widgets_values"][:2] == list(j.size())


def test_limited_and_expiring_drafts():
    d = Drafts(capacity=2)
    first = d.put(1)
    second = d.put(2)
    third = d.put(3)
    assert not d.get(first) and d.get(second) == 2 and d.get(third) == 3
    stale = Drafts(lifetime=0)
    assert stale.get(stale.put("a")) is None
