"""The measuring kit must reach every size it is meant for, show the right number, and print without supports."""
import numpy as np
import pytest
from shapely.ops import unary_union

from squeaky_cheese import kit
from squeaky_cheese.bins import BINS, bevel_inset
from test_insert import layers


def sizes():
    """Every size the kit is used for, by letter in docs/measure.md, with the room left for an error in the model."""
    for id in ("drawer-2", "drawer-3", "drawer-4", "drawer-multi-deep", "drawer-multi-shallow"):
        t = BINS[id]["tub"]
        low = 2 * bevel_inset(t, 0)
        holders = {w: sorted((r for r in t["ribs"] if r["wall"] == w and r["kind"] == "pair"), key=lambda r: r["at"]) for w in ("front", "left")}
        housing = next(r for r in t["ribs"] if r["kind"] == "housing")
        yield from ((t["width"] - low, 5), (t["depth"] - low, 5), (t["depth"] - 2 * holders["front"][0]["reach"], 5), (t["width"] - 2 * housing["reach"], 5))
        yield from ((b["at"] - a["at"] - a["width"], 2) for a, b, *_ in holders.values())
    front, back = BINS["deep-organizer-front"]["tub"], BINS["deep-organizer-back"]["tub"]
    yield from ((front["depth"] - 20, 4), (back["depth"] - 20, 4), (124 - 14, 2), (front["depth"] - 28, 4))
    yield from ((88, 3), (80, 3), (73, 3))
    yield from ((16.5 * 25.4, 6), (13 * 25.4, 6))  # the 1-drawer box, at the rim


def test_a_stick_reaches_every_size():
    for size, error in sizes():
        assert any(low <= size - error and size + error <= high for low, high in map(kit.reach, kit.STICKS)), size


@pytest.mark.parametrize("length", kit.STICKS)
def test_sticks_show_the_size_they_are_set_to(length):
    low, high = kit.reach(length)
    for size in np.round(np.linspace(low, high, 7) / 0.2) * 0.2:
        size = min(max(size, low), high)
        lower, upper = kit.bars(length, size)
        assert (lower ^ upper).volume() < 1e-6
        x0, _, _, x1, _, _ = (lower + upper).bounding_box()
        assert x1 - x0 == pytest.approx(size)
        marks, lines = kit.marks(length), kit.lines(length, size)
        zero = next(x for k, x in lines if k == 0)
        assert min(x for _, x in marks) - kit.MARK < zero
        past = max((m for m in marks if m[1] <= zero + 1e-6), default=(marks[0][0] - kit.MARK, 0))
        k = min(lines, key=lambda line: min(abs(line[1] - x) for _, x in marks))[0]
        assert past[0] + 0.2 * k == pytest.approx(size, abs=0.11) or k == kit.LINES


def test_the_slot_of_the_card_narrows_as_marked():
    outline = kit.card().slice(1).to_polygons()
    from shapely.geometry import LineString, Polygon
    shape = Polygon(outline[0])
    for width in (12, 14, 16):
        x = kit.slot(width)
        assert LineString([(x, 28 - 12), (x, 28 + 12)]).difference(shape).length == pytest.approx(width, abs=0.02)


def test_kit_prints_without_supports():
    layer = 0.2
    for solid in kit.kit().values():
        cut = layers(solid, layer)
        assert all(above.difference(below.buffer(layer + 0.02, join_style="mitre")).area < 0.01 for below, above in zip(cut, cut[1:]))
        assert len(solid.decompose()) == 1
