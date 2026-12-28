"""What is printed: it fits the bin, prints without supports, has no thin or sharp places, and its brim peels off."""
import itertools
import math
from dataclasses import replace

import numpy as np
import pytest
import shapely
import trimesh
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from helpers import area, bare, built, copies, filled, item, project, unsupported, widest_bridge
from squeaky_cheese import printfile, solid
from squeaky_cheese.arrange import arranged
from squeaky_cheese.bins import BINS, CONTAINERS
from squeaky_cheese.blank import ARC, pieces, usual_gap, usual_nozzle
from squeaky_cheese.check import faults, issues
from squeaky_cheese.insert import tiers
from squeaky_cheese.limits import BRIDGE, BRIM, BRIM_GAP, GRIP, LAYER, NOZZLES, STRAND, TONGUE, WALL
from squeaky_cheese.objects import typed

SMALL = CONTAINERS["low-profile-small"]
ORGANIZERS = ["low-profile-small", "low-profile-large", "organizer-small", "organizer-large"]
RAISED = [i for i, c in CONTAINERS.items() if any(b["kind"] in ("dome", "pad") for b in c.blocks)]


# --- the outside ---

@pytest.mark.parametrize("bin", BINS)
def test_solids_are_closed_and_stay_in_the_bin(bin):
    p, container = project(bin, fit=0.4), CONTAINERS[bin]
    for *_, body in built(p) + built(p, solid.gauge):
        mesh = solid.to_trimesh(body)
        assert mesh.is_watertight and mesh.volume > 0
        for z in np.linspace(0.05, mesh.bounds[1][2] - 0.05, 7):
            free = container.section(z, p.fit).buffer(1e-3)
            assert all(free.covers(Point(q)) for ring in body.slice(z).to_polygons() for q in ring)


@pytest.mark.parametrize("bin", BINS)
def test_insert_can_be_lowered_in(bin):
    """What fits at one height must also fit at every height above it."""
    c = CONTAINERS[bin]
    zs = np.linspace(0, c.insert_height - 0.01, 40)
    assert all(c.section(high).buffer(1e-6).covers(c.section(low)) for low, high in zip(zs, zs[1:]))


def test_insert_is_inside_the_published_bin_models():
    """Half-widths of the tightest published reference at each height (see docs/dimensions.md)."""
    (_, _, body), = bare("low-profile-small", 0.6)
    for z in (0.5, 2, 5, 7.5):
        x1 = body.slice(z).bounds()[2]
        assert x1 <= 37.73 + 0.6 * z + 0.01      # HumanCrafted insert, printed and used in the real bin
        assert x1 <= 39 + z and x1 <= 38 + 2 * z / 3  # electronsmith and pcon bin replicas


@pytest.mark.parametrize("bin", ["organizer-small", "organizer-large"])
def test_insert_follows_the_walls_of_a_full_height_bin(bin):
    """A printed ring 84 mm wide fits 10 mm above the floor, and a caliper gives 89.4 mm at the rim. The gap to the straight
    wall between the two is the same at every height."""
    (_, _, body), = built(project(bin, notches=False))
    for z in np.linspace(12, CONTAINERS[bin].insert_height - 2, 20):
        _, y0, _, y1 = body.slice(z).bounds()
        assert (np.interp(z, (10, 96), (84, 89.4)) - (y1 - y0)) / 2 == pytest.approx(CONTAINERS[bin].gap, abs=0.05)


@pytest.mark.parametrize("bin", RAISED)
def test_insert_stands_clear_of_raised_parts_of_the_floor(bin):
    """Also with the first strands of the ceiling, which hang below their layer, and with 0.5 mm of sag."""
    solids = [body for *_, body in bare(bin, usual_nozzle(CONTAINERS[bin]))]
    for b in CONTAINERS[bin].blocks:
        if b["kind"] in ("dome", "pad"):
            w, d = b["w"] / 2, b["d"] / 2
            if b["kind"] == "dome":  # a part of a ball, everywhere that the error of its position allows, and higher under the ceiling
                top, half, middle = b["top"], b["across"] / 2, Point(b["x"], b["y"])
                ball = (half ** 2 + top ** 2) / (2 * top)
                wide = lambda z: w - half + math.sqrt(max(ball ** 2 - (ball - top + z) ** 2, 0))
                raised = solid.hull(*((middle.buffer(wide(z)), z) for z in np.linspace(0, top, 9))) + solid.prism(middle.buffer(wide(top)), 0, top + 0.7)
            else:
                shape = box(b["x"] - w, b["y"] - d, b["x"] + w, b["y"] + d)
                raised = solid.prism(shape, 0, b["top"]) + solid.prism(shape.buffer(-1), 0, b["top"] + 0.7)
            assert sum((raised ^ s).volume() for s in solids) < 1e-6
    assert all(s.bounding_box()[2] == 0 for s in solids)


@pytest.mark.parametrize("bin", BINS)
def test_air_can_get_under_the_insert(bin):
    """Lifted at 0.1 m/s, the insert must not be held down by more than twice its own weight, once it is 2 mm up. The first
    2 mm take 0.02 s. By then the gap has become wider wherever the walls are not upright: most at the bevel, and a little
    where the walls above it lean.

    Air enters through the gap at the edge (laminar flow in a slot) and the quarter of each notch that a
    finger leaves open (flow through an orifice, coefficient 0.6). The insert weighs as much as PLA at 25 % fill.
    """
    speed = 0.1
    for (insert, part, body), pair in zip(bare(bin, usual_nozzle(CONTAINERS[bin]), 34.3), bare(bin, usual_nozzle(CONTAINERS[bin]), 34.3)[0][0].notches):
        out = part.sharp(insert.height)
        size, edge, c = out.area * 1e-6, out.length * 1e-3, part.container
        # A wall at an angle moves away by sin(angle) for each mm of lift. The narrower the gap, the more a stretch of wall resists.
        low = min(c.bevel_rise, insert.height)
        walls = (low, math.atan2(c.bevel_run, c.bevel_rise)), (insert.height - low, math.radians(c.lean))
        resistance = sum(tall / (part.gap + 2 * math.sin(angle)) ** 3 for tall, angle in walls) * 1e6
        holes = 0.25e-6 * sum(n.shape.intersection(out).area for n in pair)
        # slot * dp + hole * sqrt(dp) = size * speed, a quadratic in sqrt(dp)
        slot, hole = edge / (12 * 1.8e-5 * resistance), 0.6 * holes * math.sqrt(2 / 1.2)
        suction = ((math.sqrt(hole ** 2 + 4 * slot * size * speed) - hole) / (2 * slot)) ** 2 * size
        assert suction < 2 * body.volume() * 1e-9 * 1240 * 0.25 * 9.8


# --- strength and edges ---

def narrow(shape, width):
    """Parts of an area that a disc of this width cannot reach. The disc always leaves a little in a square corner."""
    left = shape.difference(shape.buffer(-width / 2, quad_segs=16).buffer(width / 2 + 0.02, quad_segs=16))
    return [g for g in pieces(left) if g.area > 0.35 * width ** 2]


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin", BINS)
def test_inserts_have_no_narrow_parts(bin, nozzle):
    """Without pockets, nothing is narrower than a TONGUE. Between pockets, nothing is thinner than a wall."""
    filled_in = arranged(project(bin, [replace(i, auto=False, depth=12) for i in copies(4, 26, 9, 12, finger=True)], nozzle, 60, bed=(325, 320, 320)))
    assert not faults(filled_in)
    for found, least in (bare(bin, nozzle, 60), TONGUE), (built(filled_in), max(WALL, 4 * nozzle)):
        for insert, part, body in found:
            for z in np.linspace(3, insert.height - part.bevel - 0.1, 12):
                assert not narrow(area(body, z), least - 0.1), (part.name, z)


@pytest.mark.parametrize("bin, sizes", [
    ("organizer-large", [(60, 45, 25), (45, 45, 20), (90, 16, 14), (30, 30, 28)]),  # slots that end just before another pocket
    ("low-profile-large", [(83, 33, 14), (32, 27, 15), (90, 6, 20), (60, 19, 26)]),  # a slot along the wall between two pockets
    ("low-profile-small", [(66, 26, 8), (67, 20, 15)]),  # a slot over the ridge of a hollow
    ("deep-organizer-front", [(114, 18, 27), (28, 19, 23), (87, 25, 56), (127, 37, 22), (36, 16, 27), (73, 27, 58), (151, 9, 8),
                              (120, 43, 46), (113, 53, 23)])])  # walls among three openings with different floors
def test_finger_slots_leave_no_thin_walls_between_openings(bin, sizes):
    """Only what stands between openings: the space outside the insert counts as solid here."""
    p = arranged(project(bin, [typed(f"o{n}", f"o{n}", "rectangle", *size, 0) for n, size in enumerate(sizes)], 0.8, auto=True, label=9, bed=(325, 320, 320)))
    assert not faults(p)
    for insert, part, body in built(p):
        for z in {insert.level(i) + 0.1 for i in insert.items} | {insert.height - 1}:
            layer = area(body, z)
            around = box(*layer.bounds).buffer(10).difference(filled(layer))
            assert not narrow(layer.union(around.buffer(0.01)), WALL - 0.1), (part.name, z)


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin", BINS)
def test_cutouts_at_the_edge_have_no_sharp_corners(bin, nozzle):
    """Where the room for a holder or a finger notch meets the outside, the edge is round by a radius of 1 mm at least.

    Below the ridge of a roof the radius has to run out, or the edge would hang in the air there.
    """
    for height in (20, 34.3):
        for insert, part, body in bare(bin, nozzle, height):
            for z in np.linspace(0.1, insert.height - 0.1, 14):
                roofs = unary_union([box(*h.bounds) for h in part.hollows if -4.5 < z - h.apex < 0.5]).buffer(2)
                layer = filled(area(body, z)).difference(roofs).simplify(0.01)
                sharp = layer.difference(layer.buffer(-1).buffer(1.002, quad_segs=48)).difference(roofs.buffer(3))
                assert not [g.centroid.coords[0] for g in pieces(sharp) if g.area > 0.1], (part.name, z)


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin", ORGANIZERS)
def test_room_for_a_holder_cuts_no_step_into_a_finger_notch(bin, nozzle):
    """The room for the foot of a holder ends partway up. Where a notch joins it, it must lie inside the notch."""
    for height in (20, 34.3):
        (insert, part, _), = bare(bin, nozzle, height)
        for notch in insert.notches[0]:
            for h in part.hollows:
                r = part.wall
                room = box(*h.bounds).buffer(-r, join_style="mitre").buffer(r, quad_segs=ARC).intersection(part.sharp(height, part.gap))
                assert room.distance(notch.shape) > 1 or room.difference(notch.shape.buffer(0.02)).area < 0.05


def test_walls_and_bevels_follow_the_nozzle():
    walls = []
    for n in NOZZLES:
        insert, part, body = built(project(items=[item()], nozzle=n))[0]
        walls.append(part.wall)
        assert part.wall - 2 * part.bevel == pytest.approx(2 * n)
        assert body.slice(insert.height - 0.01).area() < body.slice(insert.height - part.bevel - 0.01).area() - part.bevel * 80
    assert walls == [2.0, 2.4, 3.2]
    assert usual_nozzle(SMALL) == 0.6 and usual_nozzle(CONTAINERS["drawer-3"]) == 0.8


def test_thin_walls_between_pockets_keep_a_flat_top():
    p = project(items=[item(20, 12, id="a", y=-7.5), item(20, 12, id="b", y=7.5)], nozzle=0.8, fit=0.5)
    assert not faults(p)
    (_, _, body), = built(p)
    wall = area(body, p.height - 0.01).intersection(box(-5, -3, 5, 3))
    assert wall.bounds[3] - wall.bounds[1] >= 2 * 0.8 - 0.01


def test_pocket_has_its_depth_and_size():
    p = project(items=[item()], notches=False)
    (_, _, before), = built(replace(p, items=()))
    (insert, part, after), = built(p)
    pocket, b = insert.pockets[0], part.bevel
    bevel = pocket.length * b ** 2 / 2 + math.pi * b ** 3 / 3  # a triangle along the edge and, at the corners together, a cone
    assert before.volume() - after.volume() == pytest.approx(pocket.area * 20 + bevel, rel=1e-3)


# --- printing ---

@pytest.mark.parametrize("nozzle, height", [(0.4, 34.3), (0.6, 34.3), (0.8, 15), (0.8, 300)])
@pytest.mark.parametrize("bin", BINS)
def test_prints_without_supports(bin, nozzle, height):
    """Each layer rests on the one below and reaches past it by no more than a 45 degree slope or a short bridge allows."""
    p = project(bin, [item(finger=True, depth=8)], nozzle, height)
    for *_, body in built(p) + built(p, solid.gauge):
        assert not unsupported(body, nozzle / 2, widest_bridge(bin))
        assert len(body.decompose()) == 1 or any("into pieces" in i["message"] for i in issues(p))


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin", BINS)
def test_support_under_wide_ceilings(bin, nozzle):
    """No strand of a ceiling spans more than STRAND, in either direction. The support touches nothing, and an empty layer
    parts it from the ceiling at every layer height, also when the first layer has another height than the rest."""
    parts = bare(bin, nozzle, 40)
    assert any(not solid.support(part).is_empty() for _, part, _ in parts) == (widest_bridge(bin) > BRIDGE)
    for _, part, body in parts:
        grid = solid.support(part)
        for h in part.hollows if not grid.is_empty() else ():
            ceiling = area(body, h.apex + 0.01).intersection(box(*h.bounds).difference(area(body, h.apex - 0.01)))
            assert (grid ^ body).volume() == 0 and grid.bounding_box()[2] == 0
            assert ceiling.difference(area(grid, 0.01)).buffer(-STRAND / 2 - 0.01).is_empty
            for layer, first in itertools.product(np.arange(0.2, 0.601, 0.05) * nozzle, np.arange(0.25, 0.76, 0.1) * nozzle):
                middles = first + layer * (np.arange(200) + 0.5)
                empty = np.sum((middles > grid.bounding_box()[5]) & (middles < h.apex))
                assert 1 <= empty and (empty - 1) * layer < LAYER * nozzle


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin", BINS)
def test_brim_and_first_two_layers(bin, nozzle):
    """The gap to the brim is the same along the complete edge, also in the notches and around the corners. Closer, the brim
    fuses to the part, and wider or missing, it does not hold the edge down. The second layer has the outline of the first:
    past it, it would be printed on top of the brim. There is no brim in the hollow over a dome."""
    for *_, body in bare(bin, nozzle, 40):
        ring = solid.brim(body, nozzle)
        for layer in (nozzle / 4 + 0.01, nozzle / 2, nozzle * 3 / 4 - 0.01):  # the first layer is printed, the second is not
            assert layer / 2 < ring.bounding_box()[5] < layer + nozzle / 8
        first, second, brim = area(body, nozzle / 4), area(body, nozzle * 3 / 4), area(ring, 0.01)
        assert first.area > 0 and filled(first).symmetric_difference(filled(second)).area < 0.05
        edge = np.concatenate([shapely.line_interpolate_point(g.exterior, np.arange(0, g.exterior.length, 0.2)) for g in pieces(first)])
        gaps = shapely.distance(edge, brim)
        assert BRIM_GAP - 0.015 < gaps.min() and np.quantile(gaps, 0.99) < BRIM_GAP + 0.015  # curves are printed as short lines
        assert gaps.max() < 2 ** 0.5 * BRIM_GAP + 0.001  # in the square inner corners of the hollow over a pad
        assert BRIM - 1 < ring.bounding_box()[3] - first.bounds[2] - BRIM_GAP <= BRIM + 0.05


def test_exported_3mf_contains_the_brim(tmp_path):
    import zipfile
    made = printfile.write(project(notches=False), tmp_path)
    config = zipfile.ZipFile(made["path"]).read("Metadata/model_settings.config").decode()
    assert 'value="brim"' in config and 'key="elefant_foot_compensation" value="0"' in config
    loaded = trimesh.load(made["path"])
    assert len(loaded.geometry) == 2 and loaded.extents[0] == pytest.approx(made["parts"][0]["size"][0], abs=1)


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin", BINS)
def test_gauge_is_one_thin_piece(bin, nozzle):
    for insert, part, body in bare(bin, nozzle):
        ring = solid.gauge(insert, part)
        assert len(ring.decompose()) == 1
        assert ring.volume() < 0.25 * solid.Block(part, ring.bounding_box()[5]).solid().volume()


# --- parts ---

@pytest.mark.parametrize("bed", [(180, 180, 180), (238, 256, 250), (325, 320, 320), (360, 360, 360)])
@pytest.mark.parametrize("bin", BINS)
def test_parts_fit_the_bed_and_each_other(bin, bed):
    solids = [body for *_, body in built(project(bin, height=30, bed=bed))]
    for n, body in enumerate(solids):
        x, y = solid.to_trimesh(body).extents[:2] + 2 * BRIM
        assert (x <= bed[0] and y <= bed[1]) or (y <= bed[0] and x <= bed[1])
        assert all((body ^ other).volume() < 1e-3 for other in solids[:n])


def test_seams_run_between_the_holders():
    way = lambda p: tiers(p)[0].way
    for bin, x in (("drawer-3", (-69.8, 69.8)), ("drawer-4", (0,)), ("deep-organizer-front", (0,))):
        xs, ys = way(project(bin))
        assert xs == x and all(abs(y) in (54, 56) for y in ys)
    # A pocket moves the seam to the other pair of holders on the side walls.
    assert way(project("drawer-4", [item(60, 30, x=100, y=-54)]))[1] == (56,)


def test_a_rectangular_bed_takes_a_part_turned_by_90_degrees():
    p = project("organizer-half", bed=(325, 300, 320))  # 203 x 305 mm
    assert tiers(p)[0].way == ((), ())
    made, = printfile.pieces(p)
    assert made.mesh.extents[0] > made.mesh.extents[1] and made.brim.extents[0] <= 325
    assert any("printer builds up to" in i["message"] for i in issues(project("tool-box", height=100, bed=(256, 256, 90))))


def test_thin_walls_at_a_seam_are_reported():
    p = project("drawer-4", [item(60, 30, x=31)], fit=0.4)
    assert any("beside a seam" in i["message"] for i in issues(p))
    assert not faults(replace(p, items=(item(60, 30, x=0),)))  # squarely across the seam


# --- finger notches ---

@pytest.mark.parametrize("bin", BINS)
def test_notches_lift_level_and_leave_walls(bin):
    p = project(bin, [item(60, 13, depth=12, angle=30)])
    insert, = tiers(p)
    for part, (a, b) in zip(insert.parts, insert.notches):
        a_cut, b_cut = (n.shape.intersection(part.sharp(CONTAINERS[bin].height)) for n in (a, b))
        assert affinity.rotate(a_cut, 180, origin=part.frame[:2]).symmetric_difference(b_cut).area < 1e-6
        for n in (a, b):
            for hole in filter(None, (n.shape, n.undercut)):
                assert hole.distance(insert.pockets[0]) >= part.wall - 1e-6
            for h in part.hollows:  # what stands between a notch and a holder on the same wall is at least as wide as the notch is deep
                gap = n.shape.distance(box(*h.bounds))
                assert gap == 0 or gap >= (GRIP if h.side == {0: "right", 90: "back", 180: "left", 270: "front"}.get(n.turn) else TONGUE) - 1e-6


def test_notches_give_way_and_say_so():
    p = project(items=[item(68, 68, depth=12)])
    assert tiers(p)[0].notches == [[]] and any("finger notches" in i["message"] for i in issues(p))
