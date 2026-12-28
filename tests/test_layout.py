"""Where the pockets go, how tall the insert gets, and what is reported about it."""
import math
from dataclasses import replace

import numpy as np
import pytest
from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from helpers import TIERS, WIDE, area, boards, built, copies, item, project, unsupported, widest_bridge
from squeaky_cheese import solid
from squeaky_cheese.arrange import _sum, arranged, beside as beside_others, capacity, homes, places, spot
from squeaky_cheese.bins import BINS, CONTAINERS
from squeaky_cheese.blank import Region, pieces, usual_gap
from squeaky_cheese.check import faults, issues
from squeaky_cheese.insert import form, settled, tiers
from squeaky_cheese.limits import FINGER, GRASP, GRIP, HEAD, LIP, NOZZLES, PINCH, REACH, TONGUE, WALL
from squeaky_cheese.objects import positions, typed


def messages(p, level=None):
    return [i["message"] for i in issues(p) if level in (None, i["level"])]


def only(p):
    """The insert of a project with one tier."""
    insert, = tiers(p)
    return insert


def top(insert, i):
    return insert.level(i) + i.thickness


def beside(p):
    """The least clear space beside an object."""
    return min((space for space, _ in only(p).tight(99)), default=99)


# --- heights and depths ---

@pytest.mark.parametrize("bin", ["low-profile-small", "organizer-large", "drawer-2", "drawer-4"])
@pytest.mark.parametrize("length, width, thickness, finger", [(17.8, 4.6, 22.5, False), (60, 20, 6, True), (30, 30, 10, False)])
def test_height_and_depth_follow_from_the_objects(bin, length, width, thickness, finger):
    p = arranged(project(bin, copies(2, length, width, thickness, finger=finger), auto=True, bed=WIDE))
    insert = only(p)
    assert not faults(p) and insert.over == 0
    for i in p.items:
        assert insert.level(i) >= WALL - 0.01
        assert i.depth == pytest.approx(thickness) if finger else i.depth >= thickness / (3 if i.raised else 2)
    # No taller than one of its reasons: the deepest pocket on the lowest floor that is free there, or the least height of an insert
    room = lambda z: insert.blank.region(z).shape
    lower = [insert.level(i) - 0.3 for i in p.items]
    assert p.height <= insert.blank.least(0) + 0.1 or any(z < WALL or not room(z).contains(pocket) for z, pocket in zip(lower, insert.pockets))


def test_a_height_or_depth_set_by_a_person_stays():
    p = settled(project(items=[item(20, 20, x=25, y=25, thickness=12, depth=5)], height=20))
    assert (p.height, p.items[0].depth) == (20, 5)
    p = settled(replace(p, auto=True))  # only the height follows: the depth, and a floor that clears the bevel
    assert p.items[0].depth == 5 and LIP <= p.height < 20


def test_an_object_stays_below_the_highest_point_under_the_lid():
    p = settled(project(items=[item(20, 5, x=0, y=20, thickness=30, auto=True)], height=30))
    assert only(p).over == 0 and p.items[0].depth > 30 - PINCH


@pytest.mark.parametrize("bin", BINS)
def test_one_highest_point_for_inserts_and_objects(bin):
    """A higher one gives a warning that names the point and the excess, and does not stop the export."""
    c = CONTAINERS[bin]
    most = c.insert_height + c.spare
    fits = project(bin, [item(10, 10, thickness=most - 12, depth=10, x=0, y=20)], height=22)
    assert not any("higher than" in m for m in messages(fits))
    for p in replace(fits, height=most + 2), replace(fits, items=(replace(fits.items[0], thickness=most - 10),)):
        found = [i for i in issues(p) if "higher than" in i["message"]]
        assert [i["level"] for i in found][:1] == ["warning"]
        assert f"2.0 mm higher than fits in this container, which is {most:.1f} mm" in found[0]["message"]


def test_equal_objects_share_one_warning():
    p = boards("low-profile-small", 16)
    p = replace(p, items=tuple(replace(i, thickness=i.thickness + 9) for i in p.items))
    high = [m for m in messages(p) if "higher than fits" in m]
    assert high and all(" more: " in m for m in high) and len(high) <= 2  # one for each of the two heights


def test_an_unknown_height_gives_a_warning():
    compartment = typed("i1", "Screws", "rectangle", 30, 30, None, 1, depth=15)
    for i in (compartment, item(30, 30, depth=15, assumed=True)):
        p = project(items=[i])
        assert any("height is not known" in m for m in messages(p, "warning")) and not faults(p)


def test_raised_parts_of_the_floor_do_not_make_the_insert_taller():
    for bin, count in ("low-profile-large", 40), ("low-profile-small", 14):
        p = boards(bin, count, 0.6)
        assert settled(replace(p, tub={"blocks": ()})).height == p.height


def test_a_pocket_leaves_a_floor_over_the_hollow_for_a_dome():
    p = project(items=[item(20, 20, depth=20, finger=True)], height=34.3)
    assert not faults(p)
    p = replace(p, items=(replace(p.items[0], depth=p.height - 3.8),))  # the hollow ends 2 mm above the floor, and a floor of 2 mm belongs above it
    assert any("raised part of the floor" in m for m in messages(p, "error"))


# --- equal objects ---

@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin, count, places", [("low-profile-large", 40, 4), ("low-profile-small", 16, 2)])
def test_boards_get_finger_room_two_heights_and_labels(bin, count, places, nozzle):
    p = boards(bin, count, nozzle, label=9)
    assert not issues(p)
    (insert, _, body), = built(p)
    assert len(insert.labels) == places and all(y1 - y0 == pytest.approx(9) and x1 - x0 > 25 for x0, y0, x1, y1 in insert.labels)
    flat = area(body, p.height - 0.01).buffer(0.05)
    assert all(flat.contains(box(*s)) for s in insert.labels)
    tops = {round(top(insert, i), 1) for i in p.items}
    assert len(tops) == 2 and insert.over == 0 and max(tops) - min(tops) > 3.5


@pytest.mark.parametrize("nozzle", NOZZLES)
def test_more_boards_share_the_finger_room_there_is(nozzle):
    p = boards("low-profile-small", 20, nozzle, label=9)
    insert = only(p)
    assert [i["level"] for i in issues(p)] == ["warning"] and "room for a finger" in messages(p)[0]
    assert beside(p) > 5 and insert.over == 0
    assert len(insert.labels) == 2 and len(insert.notches[0]) == 2 and 8 <= sum(i.raised for i in p.items) <= 12


def test_objects_spread_over_the_room_there_is():
    p = boards("low-profile-small", 10, label=9)
    insert = only(p)
    assert REACH + 2 < beside(p) <= GRIP + 0.1
    assert len(insert.labels) == 2 and insert.notches[0] and p.height == boards("low-profile-small", 16, label=9).height


def test_a_roomier_layout_is_not_missed():
    """The first grid that fits is not the one with the most room: 5 rows instead of 3."""
    assert beside(boards("low-profile-small", 11, label=9)) > 12


@pytest.mark.parametrize("bin, count, finger", [("low-profile-small", 10, False), ("low-profile-half", 12, True)])
def test_spacing_is_the_least_space_between_objects(bin, count, finger):
    def laid(spacing, count=count):
        size = (40, 10) if finger else (17.8, 4.6)
        p = arranged(project(bin, copies(count, *size, 20, finger=finger), 0.8, fit=0.5, auto=True, spacing=spacing))
        return p, [m for m in messages(p) if "spacing" in m or "for a finger" in m]
    for spacing in (None, 2, 5, 9):  # a small value allows less space and does not take away what there is
        p, notes = laid(spacing)
        assert beside(p) >= max(spacing or 0, beside(laid(None)[0])) - 0.3 and not notes
    p, notes = laid(100, 2 * count)
    assert len(notes) == 1 and "less than the spacing of 100 mm" in notes[0]


SIZES = 22.5, 17.8, 4.6  # length, width and thickness of a small circuit board in its case


@pytest.mark.parametrize("bin, counts", [("low-profile-small", (4, 19, 14)), ("low-profile-large", (14, 40, 35)), ("drawer-3", (165, 418, 330))])
def test_as_many_as_fit_are_no_fewer_than_before(bin, counts):
    """The numbers are those of the first published version, for the three ways to stand, with room for a finger and labels."""
    p = project(bin, nozzle=0.8, auto=True, label=9, bed=WIDE)
    flat = typed("i1", "Board", "rectangle", 22.5, 17.8, 15, 1)
    ways = [flat, typed("i1", "Board", "rectangle", 17.8, 4.6, 22.5, 1), typed("i1", "Board", "rectangle", 22.5, 4.6, 17.8, 1)]
    for i, least in zip(ways, counts):
        most = capacity(p, i)
        full = arranged(replace(p, items=tuple(replace(i, id=f"i{n}") for n in range(most))))
        assert most >= least and not faults(full) and only(full).over == 0


def test_little_finger_room_is_reported():
    p = project(items=[item(18, 5, id="a", y=-4, depth=12), item(18, 5, id="b", y=4, depth=12)])
    assert any("room for a finger" in m for m in messages(p))


# --- faults ---

@pytest.mark.parametrize("change, words", [({"x": 30}, "outer wall"), ({"depth": 34}, "most this insert allows"), ({"length": 80, "x": 0}, "separator holder")])
def test_faults_are_reported(change, words):
    assert any(words in m for m in messages(project(items=[item(**change)]), "error"))


def test_good_layouts_have_no_faults():
    assert not faults(project(items=[item(finger=True)]))
    assert not faults(arranged(project(items=[item(id=f"i{n}", length=28, width=15) for n in range(4)])))


# --- one object, and unlike ones ---

def calipers(length=232.0, **kw):
    """Calipers with 2 mm between the jaws, as an item around its own middle."""
    shape = unary_union([box(0, 0, 232, 16), box(22, -12, 92, 28), Polygon([(0, 0), (20, 0), (20, -22), (12, -40), (9, -40), (0, -14)]),
                         Polygon([(22, 0), (44, 0), (44, -14), (26, -40), (22, -40)]), Polygon([(6, 16), (20, 16), (20, 32), (17, 32)]),
                         Polygon([(22, 16), (38, 16), (24, 32), (22, 32)])])
    shape = affinity.scale(shape, length / 232, length / 232, origin=(0, 0))
    x0, y0, x1, y1 = shape.bounds
    shape = affinity.translate(shape, -(x0 + x1) / 2, -(y0 + y1) / 2)
    return item(name="calipers", outline=tuple(shape.exterior.coords)[:-1], thickness=15, depth=15, finger=True, **kw)


def test_pocket_leaves_no_thin_tongue_in_a_gap_of_the_outline():
    i = calipers()
    exact, usual, simple = Polygon(i.outline).buffer(i.clearance), form(i).pocket, form(replace(i, simple=True)).pocket
    for shape, width in ((usual, TONGUE), (simple, FINGER)):
        assert shape.buffer(1e-3).covers(exact)
        # Closing the gaps again changes nothing, so none is narrower than this
        assert shape.buffer(width / 2 - 0.05).buffer(0.05 - width / 2).difference(shape).area < 1
    assert exact.area < usual.area < simple.area


def test_finger_slot_is_where_a_hand_can_span_the_object():
    f = form(calipers())
    x, (low, high) = f.grip
    assert high - low <= GRASP + 1.5 and abs(x - f.pocket.centroid.x) < FINGER
    _, y0, _, y1 = f.slot.bounds
    assert y1 - y0 == pytest.approx(high - low + FINGER)
    moved = form(calipers(grip=80)).slot  # on the beam, which is 17 mm wide with its clearance
    assert np.ptp(moved.bounds[1::2]) == pytest.approx(17 + FINGER, abs=0.1)
    assert form(item(finger=True)).grip[0] == 0


@pytest.mark.parametrize("length, angle, apart", [(150, 0, 6.7), (150, 0, WALL), (130, 45, WALL), (90, 200, 12)])
def test_the_zone_around_a_pocket_is_exactly_where_another_would_come_too_close(length, angle, apart):
    first, second = form(calipers(130)).pocket, affinity.rotate(form(calipers(length)).pocket, angle, origin=(0, 0))
    zone = _sum(first.buffer(apart), affinity.rotate(second, 180, origin=(0, 0)))
    x0, y0, x1, y1 = zone.bounds
    for x, y in np.random.default_rng(0).uniform((x0, y0), (x1, y1), (1500, 2)):
        if zone.boundary.distance(Point(x, y)) > 0.1:
            assert zone.contains(Point(x, y)) == (first.distance(affinity.translate(second, x, y)) < apart)


def test_spot_finds_a_place_exactly_when_there_is_one():
    square, diagonal = Region(box(-50, -50, 50, 50)), 100 * 2 ** 0.5 - 10  # the longest bar 10 mm wide
    bar = lambda length: box(-length / 2, -5, length / 2, 5)
    assert spot(bar(99), square)[0] == 0
    assert spot(bar(diagonal - 0.2), square)[0] % 90 == 45
    assert spot(bar(diagonal + 0.2), square) is None


def test_lone_item_is_placed_at_the_angle_that_fits():
    p = arranged(project(items=[item(100, 8, thickness=15, auto=True)], auto=True))
    assert p.items[0].angle % 90 and not faults(p)


def test_object_too_large_for_the_bin_is_reported_once_with_containers_that_hold_it():
    p = arranged(project("low-profile-large", [calipers()], auto=True))
    error, = messages(p, "error")
    assert "232 x 72 mm is too large" in error
    fits = homes(p.items[0], 0.4)
    assert BINS[fits[0]]["name"] in error and "low-profile-large" not in fits
    for bin in fits:
        assert not faults(arranged(project(bin, [calipers()], auto=True))), bin


@pytest.mark.parametrize("bin", ["drawer-2", "drawer-3", "drawer-4"])
@pytest.mark.parametrize("bars", [((170, 45), (200, 30)), ((150, 40), (90, 90), (60, 60)), ((180, 14), (120, 50), (45, 45), (110, 20))])
def test_unlike_tools_are_arranged_with_sound_walls_beside_the_seams(bin, bars):
    """The calipers are longer than one part of the insert, and the finger slots reach out past the objects."""
    tools = [calipers(id="i0")] + [item(a, b, id=f"i{n}", finger=True) for n, (a, b) in enumerate(bars, 1)]
    p = arranged(project(bin, tools, 0.8, auto=True, fit=0.5, bed=WIDE))
    assert len(only(p).parts) > 1 and not faults(p)


def in_a_bin(bin, *sizes):
    return arranged(project(bin, [typed(f"o{n}", f"o{n}", "rectangle", *size, 0) for n, size in enumerate(sizes)], 0.8, auto=True, label=9, bed=WIDE))


@pytest.mark.parametrize("bin, sizes", [
    ("low-profile-small", [(60, 25, 12), (50, 12, 14), (30, 8, 28), (20, 20, 20)]),
    ("low-profile-large", [(60, 25, 12), (60, 25, 30), (50, 12, 14), (30, 8, 28), (20, 20, 20)]),
    ("low-profile-small", [(24, 23, 19), (67, 17, 22), (61, 7, 23)]),  # rows of different width between the holders
    ("organizer-small", [(28, 13, 37), (69, 29, 13), (50, 18, 67)])])
def test_a_low_object_uses_the_space_above_the_bevel_beside_a_tall_one(bin, sizes):
    """The bins widen upwards. A tall object needs a low floor, which must not keep the others down where there is no space."""
    p = in_a_bin(bin, *sizes)
    assert not faults(p) and not any(t.over for t in tiers(p)), messages(p)


def test_unlike_objects_get_room_for_a_finger_where_there_is_space():
    """An object with a finger slot needs less space beside it than its neighbour. The greater need counts."""
    p = in_a_bin("drawer-3", (180, 14, 12), (120, 50, 30), (45, 45, 20), (110, 20, 18), (90, 90, 25), (60, 60, 22))
    assert not faults(p) and not tiers(p)[0].tight(REACH - 0.05)


def test_an_insert_that_can_be_lifted_out_comes_before_more_space_than_a_finger_needs():
    p = in_a_bin("low-profile-large", (30, 20, 28), (46, 27, 15), (50, 33, 12), (70, 22, 22))
    insert = tiers(p)[0]
    assert not faults(p) and all(insert.notches) and not insert.tight(REACH - 0.05)


@pytest.mark.parametrize("bin", ["drawer-3", "tool-case", "tool-box"])
@pytest.mark.parametrize("length", [90, 130, 170, 210, 232])
def test_an_object_that_the_program_places_passes_the_check(bin, length):
    """Alone in the container, and as a new object among others that stay where they are."""
    p = arranged(project(bin, [calipers(length, id="a")], auto=True))
    assert not faults(p)
    for n, tool in enumerate((calipers(150, id="b"), item(170, 14, id="c", finger=True), item(70, 70, id="d"))):
        added = beside_others(p.adding([replace(tool, is_new=True)]))
        if added:  # else there is no room, and the program lays everything out again
            p = added
            assert not faults(p), n


# --- two tiers ---

DEEP = [b for b in BINS if BINS[b].get("tiers")]


def test_only_deep_bins_without_holders_have_tiers():
    assert DEEP and all(not CONTAINERS[b].ribs and CONTAINERS[b].insert_height > 80 for b in DEEP)


@pytest.mark.parametrize("bin", DEEP)
@pytest.mark.parametrize("z0", [5, 20, 45])
def test_the_space_for_an_upper_tier_has_the_walls_of_the_bin(bin, z0):
    c = CONTAINERS[bin]
    for z in (0, 3, 12, 30):
        assert c.above(z0).outline(z).symmetric_difference(c.outline(z0 + z)).area < 1e-6


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin, count", [("organizer-large", 64), ("organizer-small", 24)])
def test_two_tiers_stand_in_the_bin(bin, count, nozzle):
    p, c = boards(bin, count, nozzle, upper=TIERS), CONTAINERS[bin]
    assert not faults(p) and not any("notches" in m for m in messages(p))
    (low, _, a), (up, _, b) = built(p)
    seat = up.blank.container.base
    assert len(low.items) == len(up.items) == count // 2
    assert seat == pytest.approx(low.reach + HEAD) and seat + up.height <= c.insert_height + 0.01
    b = b.translate((0, 0, seat))
    assert a.bounding_box()[5] == pytest.approx(seat) and (a ^ b).volume() < 1e-3
    for body in (a, b):
        assert solid.to_trimesh(body).is_watertight and len(body.decompose()) == 1
        z0, z1 = body.bounding_box()[2], body.bounding_box()[5]
        for z in np.linspace(z0 + 0.05, z1 - 0.05, 9):
            assert c.section(z, p.fit).buffer(1e-3).covers(area(body, z))
    # The upper tier is wider than the lower one by the lean of the walls, and it rests on all four posts.
    lean = 2 * math.tan(math.radians(c.lean))
    wide = lambda s, z: np.ptp(area(s, z).bounds[::2])
    assert wide(b, seat + 10) - wide(a, 15) == pytest.approx(lean * (seat + 10 - 15), abs=0.1 + lean * nozzle)
    rests = pieces(area(a, seat - 0.01).intersection(area(b, seat + 0.01)))
    assert len(rests) == 4 and min(g.area for g in rests) > 40


def test_posts_keep_clear_of_pockets_and_objects():
    low, _, body = built(boards("organizer-large", 72, label=9, upper=TIERS))[0]
    posts = area(body, low.height + 0.5)
    assert min(pocket.distance(posts) for pocket in low.pockets) > WALL - 0.1
    assert low.labels and all(box(*b).distance(posts) > 0 for b in low.labels)


def test_flush_objects_need_no_posts():
    low, up = tiers(arranged(project("organizer-large", copies(8, 17.8, 4.6, 22.5, finger=True), auto=True, bed=WIDE, upper=TIERS)))
    assert not low.blank.post_outlines and up.blank.container.base == low.height


def test_the_tallest_objects_go_below_and_a_chosen_tier_stays():
    bars = [item(60, 25, id=f"i{n}", thickness=h, auto=True, finger=True) for n, h in enumerate((12, 30, 14, 28))]
    p = arranged(project("organizer-large", bars, 0.6, auto=True, fit=0.5, bed=WIDE, upper=TIERS))
    assert [i.upper for i in p.items] == [True, False, True, False] and not faults(p)
    p = arranged(p.with_items([replace(p.items[0], tier="lower")]))
    assert not p.items[0].upper


def test_objects_too_tall_for_two_tiers_are_reported():
    bars = [item(60, 30, id="a", thickness=55, auto=True), item(60, 30, id="b", thickness=50, auto=True)]
    p = arranged(project("organizer-large", bars, 0.6, auto=True, fit=0.5, bed=WIDE, upper=TIERS))
    assert any(m.startswith("Upper tier") and "higher than fits" in m for m in messages(p))


@pytest.mark.parametrize("nozzle", NOZZLES)
@pytest.mark.parametrize("bin, count", [("organizer-large", 64), ("organizer-small", 24)])
def test_tiers_print_without_supports(bin, count, nozzle):
    for *_, body in built(boards(bin, count, nozzle, upper=TIERS)):
        assert not unsupported(body, nozzle / 2, widest_bridge(bin))


# --- half a bin ---

@pytest.mark.parametrize("bin", ["low-profile-large", "organizer-large"])
def test_two_halves_stand_side_by_side_in_the_bin(bin):
    """An insert for half a bin fits the other half when it is turned around, and the bin alone holds it in place."""
    p = arranged(project(f"{bin}-half", copies(3, 30, 12, 20, finger=True), auto=True, label=9))
    (insert, _, body), = built(p)
    assert not issues(p) and insert.labels and insert.notches[0]
    turned, c = body.rotate((0, 0, 180)), CONTAINERS[bin]
    assert (body ^ turned).volume() == 0 and turned.bounding_box()[0] - body.bounding_box()[3] == pytest.approx(usual_gap(c), abs=0.05)
    for z in np.linspace(0.05, insert.height - 0.05, 9):
        assert c.section(z, 0.8 * usual_gap(c)).buffer(1e-3).covers(area(turned, z))
    slid = body.translate((3, 0, 0))
    assert any(not c.section(z).covers(area(slid, z)) for z in np.linspace(0.05, insert.height - 0.05, 40))
