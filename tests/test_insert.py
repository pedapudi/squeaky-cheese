import math

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from squeaky_cheese import insert
from squeaky_cheese.bins import BINS, octagon_at, section


def project(bin="low-profile-small", items=(), **kw):
    return {"bin": bin, "tub": {}, "height": BINS[bin]["tub"]["insert_height"], "fit": 0.4, "confidence": BINS[bin]["confidence"], "items": list(items), **kw}


def item(length=40, width=20, **kw):
    return {"id": "i1", "name": "bar", "outline": list(box(-length / 2, -width / 2, length / 2, width / 2).exterior.coords)[:-1],
            "thickness": 20, "depth": 20, "clearance": 0.5, "finger": False, "x": 0, "y": 0, "angle": 0, **kw}


TUB = BINS["low-profile-small"]["tub"]


@pytest.mark.parametrize("bin", BINS)
def test_solids_are_closed_and_stay_in_the_bin(bin):
    p, tub = project(bin), BINS[bin]["tub"]
    for solid in (insert.build(p, tub), insert.gauge(p, tub)):
        mesh = insert.to_trimesh(solid)
        assert mesh.is_watertight and mesh.volume > 0
        for z in np.linspace(0.05, mesh.bounds[1][2] - 0.05, 7):
            cut = solid.slice(z).to_polygons()
            free = section(tub, z, p["fit"]).buffer(1e-3)
            assert all(free.covers(box(x, y, x, y).centroid) for ring in cut for x, y in ring)


@pytest.mark.parametrize("bin", BINS)
def test_insert_can_be_lowered_in(bin):
    """What fits at one height must also fit at every height above it."""
    tub = BINS[bin]["tub"]
    zs = np.linspace(0, tub["insert_height"] - 0.01, 40)
    for low, high in zip(zs, zs[1:]):
        assert section(tub, high).buffer(1e-6).covers(section(tub, low))


def test_insert_is_inside_the_published_bin_models():
    """Half-widths of the tightest published reference at each height (see docs/dimensions.md)."""
    for z in (0.5, 2, 5, 7.5):
        x1 = octagon_at(TUB, z, 0.4).bounds[2]
        assert x1 <= 37.73 + 0.6 * z + 0.01      # HumanCrafted insert, printed and used in the real bin
        assert x1 <= 39 + z and x1 <= 38 + 2 * z / 3  # electronsmith and pcon bin replicas


def test_gauge_is_a_thin_ring():
    solid = insert.gauge(project(), TUB)
    ring = solid.slice(7)
    assert ring.area() < 1.35 * insert.WALL * octagon_at(TUB, 7).length
    assert solid.volume() < 0.15 * insert.block(TUB, 15, 0.4).volume()


def test_pocket_has_its_depth_and_size():
    p = project(items=[item()], notches=False, vents=False)
    before, after = insert.build({**p, "items": []}, TUB).volume(), insert.build(p, TUB).volume()
    assert before - after == pytest.approx(insert.pocket(p["items"][0]).area * 20, rel=1e-3)


@pytest.mark.parametrize("change, words", [
    ({"x": 30}, "outer wall"), ({"depth": 34}, "most this insert allows"),
    ({"thickness": 40, "depth": 20}, "above the bin rim"), ({"length": 80, "x": 0}, "separator holder")])
def test_faults_are_reported(change, words):
    p = project(items=[item(**change)])
    assert any(words in i["message"] and i["level"] == "error" for i in insert.check(p, TUB))


def test_good_layout_has_no_errors():
    assert not [i for i in insert.check(project(items=[item(finger=True)]), TUB) if i["level"] == "error"]


def test_arrange_separates_items():
    p = project(items=[item(id=f"i{n}", length=30, width=15) for n in range(4)])
    insert.arrange(p, TUB)
    assert not [i for i in insert.check(p, TUB) if i["level"] == "error"]


def layers(solid, step=0.5):
    z = np.arange(0.01, solid.bounding_box()[5], step)
    return [unary_union([]) if not rings else _area(rings) for rings in (solid.slice(v).to_polygons() for v in z)]


def _area(rings):
    """Rings as an area: anticlockwise ones are solid, clockwise ones are holes."""
    polys = [(Polygon(r), sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, np.roll(r, -1, 0)))) for r in rings if len(r) > 2]
    return unary_union([p.buffer(0) for p, a in polys if a > 0]).difference(unary_union([p.buffer(0) for p, a in polys if a < 0]))


@pytest.mark.parametrize("height", [15, 34.3])
@pytest.mark.parametrize("bin", BINS)
def test_prints_without_supports(bin, height):
    """Each layer rests on the one below and reaches past it by no more than a 45 degree slope allows."""
    p, tub = project(bin, [item(finger=True, depth=12)], height=height), BINS[bin]["tub"]
    for solid in (insert.tabs(insert.build(p, tub), p, tub), insert.tabs(insert.gauge(p, tub), p, tub)):
        cut = layers(solid)
        for below, above in zip(cut, cut[1:]):
            assert above.difference(below.buffer(0.5 + 0.02, join_style="mitre")).area < 0.01
        assert len(solid.decompose()) == 1


@pytest.mark.parametrize("bin", BINS)
def test_air_can_get_under_the_insert(bin):
    """Lifted at 0.1 m/s, the insert must not be held down by more than twice its own weight.

    Air enters through the gap at the edge (laminar flow in a slot), the vents, and the quarter of each notch that a
    finger leaves open (flow through an orifice, coefficient 0.6). The insert weighs as much as PLA at 25 % fill.
    """
    p, tub, speed = project(bin), BINS[bin]["tub"], 0.1
    p["height"] = min(p["height"], 34.3)
    out = octagon_at(tub, p["height"])
    area, edge, gap = out.area * 1e-6, out.length * 1e-3, p["fit"] * 1e-3
    holes = (sum(v.area for v in insert.vents(p, tub)) + 0.25 * sum(n.intersection(out).area for n, *_ in insert.notches(p, tub))) * 1e-6
    # slot * dp + hole * sqrt(dp) = area * speed, a quadratic in sqrt(dp)
    slot, hole = edge * gap ** 3 / (12 * 1.8e-5 * p["height"] * 1e-3), 0.6 * holes * math.sqrt(2 / 1.2)
    suction = ((math.sqrt(hole ** 2 + 4 * slot * area * speed) - hole) / (2 * slot)) ** 2 * area
    weight = insert.build(p, tub).volume() * 1e-9 * 1240 * 0.25 * 9.8
    print(f"{bin}: suction {suction:.1f} N, weight {weight:.1f} N")
    assert suction < 2 * weight


@pytest.mark.parametrize("bin", BINS)
def test_notches_lift_level_and_leave_walls(bin):
    tub, p = BINS[bin]["tub"], project(bin, [item(60, 13, depth=12, angle=30)])
    a, b = insert.notches(p, tub)
    assert affinity.rotate(a[0], 180, origin=(0, 0)).symmetric_difference(b[0]).area < 1e-6
    for shape, under, _ in (a, b):
        for part in filter(None, (shape, under)):
            assert part.distance(insert.pocket(p["items"][0])) >= insert.WALL - 1e-6
        assert all(shape.distance(box(*c[0])) >= insert.WALL - 1e-6 for c in insert.cavities(tub, p["height"], p["fit"]))


def test_notches_give_way_and_say_so():
    p = project(items=[item(74, 74, depth=12)])
    assert insert.notches(p, TUB) == [] and any("finger notches" in i["message"] for i in insert.check(p, TUB))


def test_vents_stay_out_of_open_compartments():
    p = project(items=[item(50, 50, thickness=None)])
    assert all(v.disjoint(insert.pocket(p["items"][0])) for v in insert.vents(p, TUB))
    assert insert.vents(project(items=[item(50, 50)]), TUB)[0].within(insert.pocket(p["items"][0]))
