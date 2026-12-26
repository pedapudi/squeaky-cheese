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
    for solid in (make(p, part) for part in insert.parts(p, tub) for make in (insert.build, insert.gauge)):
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


@pytest.mark.parametrize("nozzle", insert.NOZZLES)
@pytest.mark.parametrize("bin", BINS)
def test_gauge_is_one_thin_piece(bin, nozzle):
    p, tub = project(bin, bed=(325, 320, 320)), {**BINS[bin]["tub"], "nozzle": nozzle}
    p["height"] = tub["insert_height"]
    for part in insert.parts(p, tub):
        ring = insert.gauge(p, part)
        assert len(ring.decompose()) == 1
        assert ring.volume() < 0.25 * insert.block(part, ring.bounding_box()[5], 0.4).volume()


def test_pocket_has_its_depth_and_size():
    p = project(items=[item()], notches=False, vents=False)
    before, after = insert.build({**p, "items": []}, TUB).volume(), insert.build(p, TUB).volume()
    area, edge, b = insert.pocket(p["items"][0]).area, insert.pocket(p["items"][0]).length, insert.bevel(TUB)
    bevel = edge * b ** 2 / 2 + math.pi * b ** 3 / 3  # a triangle along the edge and, at the corners together, a cone
    assert before - after == pytest.approx(area * 20 + bevel, rel=1e-3)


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


@pytest.mark.parametrize("nozzle, height", [(0.4, 34.3), (0.6, 34.3), (0.8, 15), (0.8, 300)])
@pytest.mark.parametrize("bin", BINS)
def test_prints_without_supports(bin, nozzle, height):
    """Each layer rests on the one below and reaches past it by no more than a 45 degree slope allows."""
    tub, layer = {**BINS[bin]["tub"], "nozzle": nozzle}, nozzle / 2
    p = project(bin, [item(finger=True, depth=8)], height=min(height, tub["height"]))
    for part in insert.parts(p, tub):
        for solid in (insert.tabs(make(p, part), p, part) for make in (insert.build, insert.gauge)):
            cut = layers(solid, layer)
            for below, above in zip(cut, cut[1:]):
                assert above.difference(below.buffer(layer + 0.02, join_style="mitre")).area < 0.01
            assert len(solid.decompose()) == 1 or any("into pieces" in i["message"] for i in insert.check(p, tub))


@pytest.mark.parametrize("bed", [(180, 180, 180), (238, 256, 250), (325, 320, 320), (360, 360, 360)])
@pytest.mark.parametrize("bin", BINS)
def test_parts_fit_the_bed_and_each_other(bin, bed):
    p, tub = project(bin, height=30, bed=bed), BINS[bin]["tub"]
    solids = [insert.build(p, part) for part in insert.parts(p, tub)]
    for n, (solid, part) in enumerate(zip(solids, insert.parts(p, tub))):
        x, y = insert.to_trimesh(insert.tabs(solid, p, part)).extents[:2]
        assert (x <= bed[0] and y <= bed[1]) or (y <= bed[0] and x <= bed[1])
        assert all((solid ^ other).volume() < 1e-3 for other in solids[:n])


def test_seams_run_between_the_holders():
    for bin, x in (("drawer-3", (-69.8, 69.8)), ("drawer-4", (0,)), ("deep-organizer-front", (0,))):
        xs, ys = insert.seams(project(bin), BINS[bin]["tub"])
        assert xs == x and all(abs(y) in (54, 56) for y in ys)
    # A pocket moves the seam to the other pair of holders on the side walls.
    p = project("drawer-4", [item(60, 30, x=100, y=-54)])
    assert insert.seams(p, BINS["drawer-4"]["tub"])[1] == (56,)


def test_a_rectangular_bed_takes_a_part_turned_by_90_degrees():
    tub = {**BINS["organizer-half"]["tub"]}  # 203 x 305 mm
    assert insert.seams(project("organizer-half", bed=(325, 320, 320)), tub) == ((), ())
    assert insert.fits(project(bed=(325, 320, 320)), 203.2, 304.8) == 2
    assert any("printer builds up to" in i["message"] for i in insert.check(project("tool-box", height=100, bed=(256, 256, 90)), BINS["tool-box"]["tub"]))


def test_thin_walls_at_a_seam_are_reported():
    p, tub = project("drawer-4", [item(60, 30, x=31)]), BINS["drawer-4"]["tub"]
    assert any("beside a seam" in i["message"] for i in insert.check(p, tub))
    p["items"][0]["x"] = 0  # squarely across the seam
    assert not [i for i in insert.check(p, tub) if i["level"] == "error"]


def test_walls_and_bevels_follow_the_nozzle():
    assert [insert.wall({**TUB, "nozzle": n}) for n in insert.NOZZLES] == [1.2, 1.2, 1.6]
    assert insert.nozzle(TUB) == 0.6 and insert.nozzle(BINS["drawer-3"]["tub"]) == 0.8
    p = project(items=[item()], vents=False)
    for n in insert.NOZZLES:
        solid = insert.build(p, {**TUB, "nozzle": n})
        assert solid.slice(34.29).area() < solid.slice(34.3 - 2 * n - 0.01).area() - 2 * n * 80


@pytest.mark.parametrize("bin", BINS)
def test_air_can_get_under_the_insert(bin):
    """Lifted at 0.1 m/s, the insert must not be held down by more than twice its own weight.

    Air enters through the gap at the edge (laminar flow in a slot), the vents, and the quarter of each notch that a
    finger leaves open (flow through an orifice, coefficient 0.6). The insert weighs as much as PLA at 25 % fill.
    """
    p, tub, speed = project(bin), BINS[bin]["tub"], 0.1
    p["height"] = min(p["height"], 34.3)
    for part in insert.parts(p, tub):
        _check_suction(bin, p, part, speed)


def _check_suction(bin, p, tub, speed):
    out = insert.sharp(tub, p["height"])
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
    for part in insert.parts(p, tub):
        a, b = insert.notches(p, part)
        a_cut, b_cut = (n[0].intersection(insert.sharp(part, tub["height"])) for n in (a, b))
        assert affinity.rotate(a_cut, 180, origin=insert.frame(part)[:2]).symmetric_difference(b_cut).area < 1e-6
        for shape, under, _ in (a, b):
            for hole in filter(None, (shape, under)):
                assert hole.distance(insert.pocket(p["items"][0])) >= insert.wall(tub) - 1e-6
            assert all(shape.distance(box(*c[0])) >= insert.wall(tub) - 1e-6 for c in insert.cavities(part, p["height"], p["fit"]))


def test_notches_give_way_and_say_so():
    p = project(items=[item(74, 74, depth=12)])
    assert insert.notches(p, TUB) == [] and any("finger notches" in i["message"] for i in insert.check(p, TUB))


def test_vents_stay_out_of_open_compartments():
    p = project(items=[item(50, 50, thickness=None)])
    assert all(v.disjoint(insert.pocket(p["items"][0])) for v in insert.vents(p, TUB))
    assert insert.vents(project(items=[item(50, 50)]), TUB)[0].within(insert.pocket(p["items"][0]))
