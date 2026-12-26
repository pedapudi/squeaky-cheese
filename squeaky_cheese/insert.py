"""The insert: a block shaped to the bin, with a pocket for each item.

An item is an outline in millimetres (long axis on x, centred on the origin) plus where it
sits in the bin and how deep its pocket goes. The insert's top is at z = height.

It prints standing on its floor without supports: every face that looks down slopes at 45
degrees or steeper, and starts from solid material.

An insert too large for the print bed is made in parts, which meet at the separator holders. A
part is described by the tub it goes in plus "cell", the bounds of the part's own area. The tub
also carries "nozzle", the nozzle diameter that the walls and bevels are sized for.
"""
import itertools
import math

import cv2
import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold, OpType
from shapely import affinity, maximum_inscribed_circle
from shapely.geometry import MultiLineString, MultiPoint, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

from .bins import keepouts, octagon_at
from .printers import DEFAULT

WALL = 1.2   # a thinner wall or floor bends and tears, whatever the nozzle
NOZZLES = (0.4, 0.6, 0.8)  # the common sizes above the 0.2 mm nozzle, which would take days for an insert
FINGER = 20  # width of a finger slot, an adult fingertip with room to move
GAUGE = 15   # height of the fit test ring: above the floor bevel and holder feet of the small bins (10)
LARGE = 256  # an insert longer than this takes several times the plastic of a bin insert and gets the 0.8 mm nozzle
HAND = 60    # width of a notch for three fingers, for inserts too wide to lift with one hand
SPAN = 120   # the widest insert that one hand lifts, thumb on one side and finger on the other
GRIP = 13    # depth of a finger notch, the thickness of an adult fingertip
HOOK = 5     # how far the undercut of a notch reaches under the insert, to lift with the pad of the finger
LIP = 10     # insert above the undercut, thick enough to lift by
VENT, PITCH = 10, 80  # air holes, diameter and spacing: 1.2% of the area, see test_air_can_get_under_the_insert
ROUND = 8    # radius of the upright corners. A print starts to peel off the bed at its corners, sharp ones first
ARC = 8      # segments in a quarter circle, within 0.04 mm of a true arc at the largest radius here
TAB = (8, 0.4)  # radius and thickness of the tabs that hold the corners on the bed: two layers, cut off with a knife


def nozzle_for(tub):
    """The default nozzle: 0.8 mm for drawers and other large containers, 0.6 mm for the rest."""
    return 0.8 if max(tub["width"], tub["depth"]) > LARGE else 0.6


def nozzle(tub):
    return tub.get("nozzle") or nozzle_for(tub)


def wall(tub):
    """The thinnest wall or floor: at least two passes of the nozzle side by side, so that it prints solid."""
    return max(WALL, 2 * nozzle(tub))


def bevel(tub):
    """Size of the 45 degree bevel on upper edges. Layers are half a nozzle thick, so four of them form the slope.

    Where two bevels meet on a wall of the least thickness, the wall ends in a ridge a little below the top.
    """
    return 2 * nozzle(tub)


def lead(tub):
    """Size of the bevel on the lower edges: one nozzle width, about as far as the first layer is squeezed outwards."""
    return nozzle(tub)


def _rise(tub):
    # The bin's bevel moves a corner face in by sqrt 2 times as much as a wall, so 45 degrees there needs this much height.
    return max(tub.get("bevel_rise", 0), 2 ** 0.5 * tub.get("bevel_run", 0))


def sharp(tub, z, inset=0.0):
    """The insert's outside at height z before its corners are rounded: the tub, or the part's share of it."""
    shape = octagon_at({**tub, "bevel_rise": _rise(tub)}, z, inset)
    if "cell" in tub:
        x0, y0, x1, y1 = tub["cell"]
        shape = shape.intersection(box(x0 + inset, y0 + inset, x1 - inset, y1 - inset))
    return shape


def outline(tub, z, inset=0.0):
    """The insert's outside at height z, with rounded corners and no slope that needs support."""
    return sharp(tub, z, inset).buffer(-ROUND, join_style="mitre").buffer(ROUND, quad_segs=ARC)


def frame(tub):
    """Centre and half sizes (cx, cy, w, d) of the area that this insert or part fills."""
    x0, y0, x1, y1 = sharp(tub, tub["height"]).bounds
    return (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2


def fits(project, width, depth):
    """Whether a part of this size fits the print bed with its corner tabs: 0 if it does not, 1 as it is, 2 turned by 90 degrees."""
    x, y, _ = project.get("bed", DEFAULT)
    room = 2 * TAB[0] * project.get("tabs", True)
    return 1 if width + room <= x and depth + room <= y else 2 if width + room <= y and depth + room <= x else 0


def seams(project, tub):
    """Where the insert is divided so that every part fits on the print bed, as (x positions, y positions).

    The seams run between the separator holders on opposite walls. Each part is then notched around half a holder at its
    corners, and the holders keep it in place in the bin. Among the divisions with the fewest parts, the best leaves no
    thin walls beside a seam, then crosses the fewest pockets, then has the most equal parts. A container without
    suitable holders is divided evenly, and its parts are held by the walls and by each other.
    """
    if fits(project, tub["width"], tub["depth"]):
        return (), ()
    room = min(project.get("bed", DEFAULT)[:2]) - 2 * TAB[0] * project.get("tabs", True)
    sides = [(tub["width"], ("front", "back")), (tub["depth"], ("left", "right"))]
    even = [[tuple(size * (k / n - 0.5) for k in range(1, n)) for n in range(1, math.ceil(size / room) + 1)] for size, _ in sides]
    held = []
    for (_, walls), without in zip(sides, even):
        at = sorted({r["at"] for r in tub["ribs"] if r["wall"] in walls and r["kind"] in ("pair", "ladder")})
        held.append([c for n in range(len(at) + 1) for c in itertools.combinations(at, n)] if at else without)
    spans = lambda size, cut: np.diff([-size / 2, *cut, size / 2])
    sizes = lambda way: [spans(size, cut) for (size, _), cut in zip(sides, way)]
    for ways in (held, [h + e for h, e in zip(held, even)]):
        options = [way for way in itertools.product(*ways) if all(fits(project, w, d) for w, d in itertools.product(*sizes(way)))]
        if options:
            break
    count = lambda way: (len(way[0]) + 1) * (len(way[1]) + 1)
    fewest = min(map(count, options))
    options = [way for way in options if count(way) == fewest]
    if len(options) == 1:
        return options[0]
    holes = [pocket(i) for i in project["items"]]

    def cost(way):
        lines = _seam_lines(way)
        return len(slivers(project, tub, way)), sum(h.intersects(lines) for h in holes), round(sum(map(np.ptp, sizes(way))))
    return min(options, key=cost)


def _seam_lines(way):
    xs, ys = way
    return MultiLineString([((x, -999), (x, 999)) for x in xs] + [((-999, y), (999, y)) for y in ys])


def _parts(tub, fit, way):
    # The gap between two parts is `fit` wide. Every face is moved in by `fit`, so a cell reaches half of it past its seam.
    xs, ys = ([-999, *cut, 999] for cut in way)
    if len(xs) == len(ys) == 2:
        return [tub]
    g = fit / 2
    names = lambda n, first, last: {1: [""], 2: [first, last], 3: [first, "middle", last]}.get(n, [f"{first} {k + 1}" for k in range(n)])
    rows, columns = names(len(ys) - 1, "front", "back"), names(len(xs) - 1, "left", "right")
    return [{**tub, "cell": (x0 - g, y0 - g, x1 + g, y1 + g), "part": " ".join(filter(None, (row, column)))}
            for row, y0, y1 in zip(rows, ys, ys[1:]) for column, x0, x1 in zip(columns, xs, xs[1:])]


def parts(project, tub):
    """The insert's parts from left to right, front row first: the tub itself, or one with "cell" and "part" (its name) for each."""
    return _parts(tub, project["fit"], seams(project, tub))


def slivers(project, tub, way=None):
    """Items that leave a wall beside a seam too thin to print, as (item, outline of the thin place)."""
    t, way = wall(tub), way or seams(project, tub)
    lines = _seam_lines(way)
    out = []
    for item in project["items"]:
        for shape, _ in cuts({**project, "items": [item]}, tub):
            if shape.distance(lines) >= t + project["fit"] / 2:
                continue
            for part in _parts(tub, project["fit"], way):
                left = outline(part, project["height"], project["fit"]).difference(shape)
                # What a disc as wide as the thinnest wall cannot reach. It leaves less than t squared in a square corner.
                thin = left.difference(left.buffer(0.01 - t / 2).buffer(t / 2))
                out += [(item, g) for g in getattr(thin, "geoms", [thin]) if g.area > t * t]
    return out


def cavities(tub, height, inset):
    """Room for each separator holder, as (bounds, top, bounds of the ridge, height of the ridge).

    Above `top` the cavity closes with a 45 degree roof, because a flat ceiling would need support. The roof is a gable
    across the holder or, for a wide holder on a wall, slopes up to the wall, whichever is lower. A roof that would leave
    less than a full wall of insert above it is left out, and the cavity is open at the top.
    """
    out = []
    for shape, top in keepouts(tub, inset):
        if "cell" in tub and not shape.intersects(box(*tub["cell"])):
            continue
        x0, y0, x1, y1 = b = shape.bounds
        x, y, side = (x0 + x1) / 2, (y0 + y1) / 2, _side(tub, b)
        along_x, along_y = ((y1 - y0) / 2, (x0, y, x1, y)), ((x1 - x0) / 2, (x, y0, x, y1))
        roofs = {None: [along_x, along_y],
                 "left": [along_x, (x1 - x0, (x0, y0, x0, y1))], "right": [along_x, (x1 - x0, (x1, y0, x1, y1))],
                 "front": [along_y, (y1 - y0, (x0, y0, x1, y0))], "back": [along_y, (y1 - y0, (x0, y1, x1, y1))]}[side]
        rise, ridge = min(roofs)
        out.append((b, math.inf if top + rise + wall(tub) > height else top, ridge, rise))
    return out


def lowest(project, tub):
    """The least height that closes above the strips on the floor. A lower insert is cut through by their grooves."""
    strips = {**tub, "ribs": [], "blocks": [b for b in tub["blocks"] if b["kind"] == "ridge"]}
    return max((top + rise + wall(tub) for _, top, _, rise in cavities(strips, math.inf, project["fit"])), default=0)


def _side(tub, b):
    """The wall that a holder stands on, or None for one on the floor. A ridge across the floor touches two walls."""
    w, d = tub["width"] / 2, tub["depth"] / 2
    sides = [side for side, beyond in (("left", b[0] < -w), ("right", b[2] > w), ("front", b[1] < -d), ("back", b[3] > d)) if beyond]
    return sides[0] if len(sides) == 1 else None


def free(tub, height, z, inset):
    """What the insert may occupy at height z, `inset` away from the bin and its separator holders."""
    shape = outline(tub, z, inset)
    for b, top, ridge, rise in cavities(tub, height, inset):
        t = max(0.0, (z - top) / rise)
        if t < 1:
            shape = shape.difference(box(*(p + (q - p) * t for p, q in zip(b, ridge))))
    return shape


def pocket(item):
    """The pocket outline in bin coordinates: the item's outline plus clearance, placed."""
    p = Polygon(item["outline"]).buffer(item["clearance"])
    return affinity.translate(affinity.rotate(p, item["angle"], origin=(0, 0)), item["x"], item["y"])


def finger_slot(item):
    """A slot across the middle of the item so it can be pinched out."""
    x0, y0, x1, y1 = Polygon(item["outline"]).bounds
    reach = (y1 - y0) / 2 + item["clearance"] + FINGER / 2
    slot = box(-FINGER / 2, -reach, FINGER / 2, reach).buffer(-FINGER / 4).buffer(FINGER / 4)
    return affinity.translate(affinity.rotate(slot, item["angle"], origin=(0, 0)), item["x"], item["y"])


def contours(shape, depth, widest):
    """Lines inside a pocket for the plan view, one for each 5 mm of depth, so that depth can be read off."""
    n = int(depth // 5)
    if not n or shape.is_empty:
        return []
    pitch = min(widest, 0.6 * maximum_inscribed_circle(shape).length / n)
    return [shape.buffer(-pitch * k, join_style="mitre") for k in range(1, n + 1)]


def cuts(project, tub):
    """Every (polygon, floor height) to remove from the block."""
    out = []
    for item in project["items"]:
        z = project["height"] - item["depth"]
        out.append((pocket(item), z))
        if item["finger"]:
            # The slot is only an aid, so it gives way to the outer wall instead of breaking it.
            out.append((finger_slot(item).intersection(free(tub, project["height"], z, project["fit"] + wall(tub))), z))
    return out


def notches(project, tub):
    """Two notches at the edge to lift the insert or part by, mirror images through its centre so that it rises level.

    Each is (outline, outline of the undercut). They take the room that the pockets and separator holders leave, on two
    opposite walls or corners. An undercut comes before width, and both give way when room is short. The best pair is the one that fingers can press squarely, then the closest together.
    """
    if not project.get("notches", True):
        return []
    H, (_, _, w, d) = project["height"], frame(tub)
    hooks = (HOOK, 0) if H - LIP - HOOK >= GRIP else (0,)
    sizes = (FINGER,) if 2 * min(w, d) <= SPAN else (HAND, FINGER)
    return next(filter(None, (_notch_pair(project, tub, size / 2, hook) for hook in hooks for size in sizes)), [])


def _notch_pair(project, tub, half, hook):
    H, fit, t = project["height"], project["fit"], wall(tub)
    cx, cy, w, d = frame(tub)
    c = tub.get("corner", 0)
    # (direction, distance from the centre, offset of the face's middle, room to slide along the face)
    faces = [(0, w, 0, d - c - half), (90, d, 0, w - c - half)]
    if "cell" not in tub and half - c / 2 ** 0.5 <= 2:  # a notch much wider than the corner's face would cut the corner off
        faces += [(45, (w + d - c) / 2 ** 0.5, (d - w) / 2 ** 0.5, 0), (135, (w + d - c) / 2 ** 0.5, (w - d) / 2 ** 0.5, 0)]
    holders = [box(*b) for b, *_ in cavities(tub, H, fit)]
    roof = H - LIP  # the undercut ends here, and below roof - HOOK it has its full depth
    pairs = []
    for angle, far, middle, slide in faces:
        taken = []
        for turn in (angle, angle + 180):
            for shape, z in [(h, 0) for h in holders] + cuts(project, tub):
                reach = GRIP + (hook if z < roof + t else 0) + t
                near = affinity.rotate(affinity.translate(shape, -cx, -cy), -turn, origin=(0, 0)).intersection(box(far - reach, -999, far, 999))
                if near.area > 0:
                    _, v0, _, v1 = near.bounds
                    taken.append((v0 - half - t, v1 + half + t))
        # The free place nearest the middle is the middle itself or the edge of something in the way.
        spots = [v for v in [middle] + [e for t in taken for e in t]
                 if abs(v - middle) <= slide + 1e-9 and not any(a + 1e-9 < v < b - 1e-9 for a, b in taken)]
        if spots:
            v = min(spots, key=lambda v: abs(v - middle))
            pairs.append((round(abs(math.atan2(v, far)), 2), far, angle, v))
    if not pairs:
        return []
    _, far, angle, v = min(pairs)
    notch = box(far - GRIP, v - half, far + 9, v + half).buffer(-FINGER / 4, join_style="mitre").buffer(FINGER / 4, quad_segs=ARC)
    under = box(far - GRIP - hook, v - half, far - GRIP + FINGER / 2, v + half) if hook else None
    area = box(*tub.get("cell", (-999, -999, 999, 999)))
    place = lambda p, turn: p and affinity.translate(affinity.rotate(p, turn, origin=(0, 0)), cx, cy).intersection(area)
    return [(place(notch, turn), place(under, turn), turn) for turn in (angle, angle + 180)]


def vents(project, tub):
    """Air holes from the top to the floor, evenly spaced, each moved to the nearest place where it leaves full walls.

    A hole may open in the floor of a pocket. It stays out of open compartments, whose loose parts would fall through.
    """
    if not project.get("vents", True):
        return []
    r, H, t = VENT / 2, project["height"], wall(tub)
    room = free(tub, H, 0, project["fit"] + t + r)
    for notch, under, _ in notches(project, tub):
        room = room.difference(unary_union([notch, under] if under else [notch]).buffer(t + r))
    for item in project["items"]:
        shape = unary_union([p for p, _ in cuts({**project, "items": [item]}, tub)])
        room = room.difference((shape.boundary if item.get("thickness") else shape).buffer(t + r))
    out = []
    cx, cy, w, d = frame(tub)
    nx, ny = (max(1, round(2 * side / PITCH)) for side in (w, d))
    for i in range(nx):
        for j in range(ny):
            want = Point(cx + ((2 * i + 1) / nx - 1) * w, cy + ((2 * j + 1) / ny - 1) * d)
            if not room.is_empty:
                at = nearest_points(room, want)[0]
                out.append(at.buffer(r, quad_segs=ARC))
                room = room.difference(at.buffer(VENT + t))
    return out


def _prism(shape, z0, z1):
    # Manifold fills anticlockwise contours only.
    polys = [np.asarray(orient(g).exterior.coords)[:-1] for g in getattr(shape, "geoms", [shape]) if g.area > 0]
    if not polys:
        return Manifold()
    return CrossSection(polys).extrude(z1 - z0).translate((0, 0, z0))


def _flare(shape, z, r):
    """Room for a bevel around an opening: `shape` at height z, widening at 45 degrees until it is r wider."""
    out = []
    disc = r * np.array([(math.cos(a), math.sin(a)) for a in np.arange(0, 2 * math.pi, math.pi / 8)])
    for g in getattr(shape, "geoms", [shape]):
        # Half a tenth of a millimetre is less than a printer resolves, and traced outlines have many more points than that.
        ring = np.asarray(g.simplify(0.05).exterior.coords)
        runs = [ring[:-1]] if g.convex_hull.area < g.area * 1.001 else [ring[k:k + 2] for k in range(len(ring) - 1)]
        for run in runs:
            wide = (run[:, None] + disc).reshape(-1, 2)
            out.append(Manifold.hull_points(np.vstack([np.c_[run, np.full(len(run), z)], np.c_[wide, np.full(len(wide), z + r)]])))
    return Manifold.batch_boolean(out + [_prism(shape, z, z + r)], OpType.Add)


def block(tub, height, inset, bevels=True):
    """The solid that fills the bin, or the part's cell, to `height`, `inset` away from every bin surface but the floor.

    With `bevels`, the upper edges are bevelled for the hand. The lower edges are bevelled so that a squeezed first
    layer stays inside the outline, and so that the cavities guide the insert onto the separator holders.
    """
    rise = min(_rise(tub), height)
    top, low = (min(bevel(tub), height / 4), lead(tub)) if bevels else (0, 0)
    lean = 2 ** 0.5 * tub.get("bevel_run", 0) / _rise(tub) if rise else 0  # with the lower bevel it must not pass 45 degrees
    levels = {rise: 0.0, height - top: 0.0, low: 0.0, 0.0: low * max(0.0, 1 - lean), height: top}
    points = [(x, y, z) for z, more in levels.items() for x, y in outline(tub, z, inset).buffer(-more, join_style="mitre").exterior.coords[:-1]]
    solid = Manifold.hull_points(np.array(points))  # the outside is convex, so its hull is exact
    wider = lambda b, by: (b[0] - by, b[1] - by, b[2] + by, b[3] + by)
    for b, roof, ridge, rise in cavities(tub, height, inset):
        solid -= _prism(box(*b), -1, min(roof, height + 1))
        if low:
            solid -= _hull(wider(b, low + 0.01), -0.01, b, low)
        if roof < height:
            solid -= _hull(b, roof, ridge, roof + rise)
        elif top:
            solid -= _hull(b, height - top, wider(b, top + 0.01), height + 0.01)
    return solid


def _hull(low, z0, high, z1):
    return Manifold.hull_points(np.array([(x, y, z) for (x0, y0, x1, y1), z in ((low, z0), (high, z1)) for x in (x0, x1) for y in (y0, y1)], float))


def build(project, tub):
    """The insert, or the part of it that belongs to the tub's cell."""
    H, b = project["height"], min(bevel(tub), project["height"] / 4)
    cx, cy, _, _ = frame(tub)
    solid = block(tub, H, project["fit"])
    bounds = box(*(tub["cell"] if "cell" in tub else (-999, -999, 999, 999))).buffer(b)
    holes = [(shape, z) for shape, z in cuts(project, tub) if shape.intersects(bounds)] + [(v, -1) for v in vents(project, tub)]
    for notch, under, turn in notches(project, tub):
        holes.append((notch, -1))
        if under:
            x0, y0, x1, y1 = affinity.rotate(affinity.translate(under, -cx, -cy), -turn, origin=(0, 0)).bounds
            u, z = (x0, y0, x1, y1), H - LIP - HOOK
            solid -= (_hull(u, -1, u, z) + _hull(u, z, (x1, y0, x1, y1), z + x1 - x0)).rotate((0, 0, turn)).translate((cx, cy, 0))
    for shape, z in holes:
        r = min(b, (H - z) / 2)  # a very shallow pocket keeps half its depth upright
        solid -= _prism(shape, z, H + 1) + _flare(shape, H - r, r + 0.01)
    return solid


def tabs(solid, project, tub):
    """The solid with thin round tabs at its corners, which hold them on the print bed while the plastic shrinks."""
    radius, thick = TAB
    gone = [box(*b) for b, *_ in cavities(tub, project["height"], project["fit"])] + [n for n, *_ in notches(project, tub)]
    foot = sharp(tub, 0, project["fit"]).difference(unary_union(gone))
    corners = MultiPoint(foot.convex_hull.exterior.coords[:-1])
    # The tabs reach 0.3 mm under the edge, enough to fuse with it.
    ring = corners.buffer(radius).difference(free(tub, project["height"], 0, project["fit"] + lead(tub) + 0.3))
    return solid + _prism(ring, 0, thick)


def gauge(project, tub):
    """A thin ring with the exact outside of the insert or part, to try in the bin before a full print.

    It covers the floor edge, the corners and every separator holder on the walls. The walls open upwards,
    so if this part drops in, the rest does too.
    """
    h = min(project["height"], max(GAUGE, lowest(project, tub)))
    inner = project["fit"] + wall(tub)
    # A holder in the middle of the floor is inside the ring. One that a seam runs along is part of the ring's own edge.
    edge = sharp(tub, 0, project["fit"]).exterior if "cell" in tub else Polygon().exterior
    bare = {**tub, "blocks": [b for b in tub["blocks"] if box(b["x"] - b["w"] / 2, b["y"] - b["d"] / 2, b["x"] + b["w"] / 2, b["y"] + b["d"] / 2).buffer(-1).intersects(edge)]}
    # The inside goes on above the ring, so that the grooves for the strips are closed there and the roof over them is a shell.
    inside = block(bare, h + LARGE, inner, bevels=False) + _prism(free(bare, h + LARGE, 0, inner), -1, 0.01)
    return block(tub, h, project["fit"], bevels=False) - inside


def to_trimesh(solid):
    m = solid.to_mesh()
    return trimesh.Trimesh(np.asarray(m.vert_properties)[:, :3], np.asarray(m.tri_verts), process=False)


def mesh(project, tub, make=build):
    """All parts in their places in the bin, as one mesh to look at."""
    return trimesh.util.concatenate([to_trimesh(make(project, part)) for part in parts(project, tub)])


NOTES = {
    "photo-measured": "The positions of the separator holders were measured on photos and may be off by about 3 mm. Print the fit gauge before the insert.",
    "estimated": "Some dimensions of this container are assumed to equal those of a similar one. Measure the container, or print the fit gauge before the insert.",
    "published": "Only rounded sizes are published for this container, and its floor may be narrower than its rim. Measure the container, or print the fit gauge before the insert."}


def check(project, tub):
    """What would stop this insert from printing, fitting or holding its items."""
    issues = []
    say = lambda level, text, item=None: issues.append({"level": level, "item": item and item["id"], "message": text})
    H, rim = project["height"], tub["height"]
    if H > rim:
        say("error", f"The insert is {H:.1f} mm tall and the bin is {rim:.1f} mm deep.")
    elif H > tub["insert_height"]:
        say("warning", f"Inserts up to {tub['insert_height']:.1f} mm are known to close under the lid. {H:.1f} mm is untested.")
    if H > (tallest := project.get("bed", DEFAULT)[2]):
        say("error", f"The insert is {H:.0f} mm tall and the printer builds up to {tallest:.0f} mm.")
    if H < (least := lowest(project, tub)):
        say("error", f"The grooves for the strips on the floor cut an insert of {H:.1f} mm into pieces. Make it at least {math.ceil(least)} mm tall.")
    t = wall(tub)
    placed = [(i, pocket(i)) for i in project["items"]]
    for n, (item, p) in enumerate(placed):
        z = H - item["depth"]
        if z < t:
            say("error", f"{item['name']}: pocket is {item['depth']:.1f} mm deep. The most this insert allows is {H - t:.1f} mm.", item)
        room = free(tub, H, max(z, 0), project["fit"] + t)
        if not room.contains(p):
            x0, y0, x1, y1 = room.bounds
            out = p.difference(room)
            far = max(room.distance(Point(c)) for g in getattr(out, "geoms", [out]) for c in g.exterior.coords)
            say("error", f"{item['name']}: pocket cuts {far:.1f} mm into the outer wall, a corner or a separator holder. "
                         f"At its floor (z = {z:.1f}) the free area spans {x1 - x0:.1f} x {y1 - y0:.1f} mm.", item)
        for other, q in placed[n + 1:]:
            gap = p.distance(q)
            if gap < t - 0.05:  # positions are rounded to 0.01 mm
                say("error" if gap == 0 else "warning",
                    f"{item['name']} and {other['name']}: " + ("pockets overlap." if gap == 0 else f"only {gap:.1f} mm of wall between pockets."), item)
        if item.get("thickness"):
            top = z + item["thickness"]
            if top > rim:
                say("error", f"{item['name']}: its top is {top - rim:.1f} mm above the bin rim, so the lid cannot close.", item)
            elif top > tub["insert_height"] and top > H:
                say("warning", f"{item['name']}: its top is at {top:.1f} mm. Lid clearance above {tub['insert_height']:.1f} mm is unmeasured.", item)
            if item["depth"] >= item["thickness"] and not item["finger"]:
                say("warning", f"{item['name']}: is fully below the surface and cannot be gripped. Add a finger slot or make the pocket shallower.", item)
    way = seams(project, tub)
    for item, thin in slivers(project, tub, way):
        x, y = thin.centroid.coords[0]
        say("error", f"{item['name']}: leaves less than {t:.1f} mm of wall beside a seam between parts, near x = {x:.0f}, y = {y:.0f}. "
                     "Move the pocket clear of the seam or squarely across it.", item)
    if project.get("notches", True):
        for part in _parts(tub, project["fit"], way):
            if not notches(project, part):
                name = f"the {part['part']} part" if "cell" in part else "the insert"
                say("warning", f"There is no room for the finger notches that lift {name} out. Leave {FINGER} x {GRIP} mm free at two opposite edges{'' if 'cell' in part else ' or corners'}.")
    if project["confidence"] in NOTES:
        say("warning", NOTES[project["confidence"]])
    return issues


def core(tub, height, z, inset):
    """The rectangle between the holders on opposite walls at height z, as bounds."""
    x0, y0, x1, y1 = free(tub, height, z, inset).bounds
    for b, top, _, rise in cavities(tub, height, inset):
        if z < top + rise:
            side = _side(tub, b)
            if side == "left": x0 = max(x0, b[2])
            elif side == "right": x1 = min(x1, b[0])
            elif side == "front": y0 = max(y0, b[3])
            elif side == "back": y1 = min(y1, b[1])
    return x0, y0, x1, y1


def arrange(project, tub):
    """A starting layout: items in rows, longest first. A lone item too long to lie straight goes diagonal.

    Each item stays inside one part if all of them can. Otherwise the rows run across the seams.
    """
    items, H, inset, t = project["items"], project["height"], project["fit"] + wall(tub), wall(tub)
    if not items:
        return
    z = max(0, H - max(i["depth"] for i in items))
    rooms = parts({**project, "items": []}, tub)
    if len(items) == 1 and len(rooms) == 1:
        i = items[0]
        i.update(x=0.0, y=0.0, angle=0.0)
        if not free(tub, H, z, inset).contains(pocket(i)):
            i["angle"] = 45.0
        return
    x0, y0, x1, y1 = free(tub, H, z, inset).bounds
    for bounds in ([core(r, H, z, inset) for r in rooms], [core(tub, H, z, inset)], [(x0, -math.inf, x1, math.inf)]):
        if rows := _rows(items, bounds, t):
            break
    for (x0, y0, x1, y1), shelves in rows:
        y = ((y0 + y1) / 2 if math.isfinite(y0) else 0) - (sum(r["h"] for r in shelves) + t * (len(shelves) - 1)) / 2
        for r in shelves:
            x = (x0 + x1 - r["w"]) / 2
            for i, w, angle in r["items"]:
                i.update(x=round(x + w / 2, 2), y=round(y + r["h"] / 2, 2), angle=angle)
                x += w + t
            y += r["h"] + t


def _rows(items, rooms, t):
    """Items in rows inside rooms, as (room, rows) pairs, or None if they do not all fit.

    An item goes in the emptiest room that has a place for it. This spreads the items, so that every part keeps
    some free edge for its finger notches.
    """
    out = [(room, []) for room in rooms]
    size = lambda i: np.ptp(np.array(i["outline"]), axis=0) + 2 * i["clearance"]
    for i in sorted(items, key=lambda i: -size(i)[0]):
        length, width = map(float, size(i))
        used = lambda o: sum(w * r["h"] for r in o[1] for _, w, _ in r["items"]) / ((o[0][2] - o[0][0]) * (o[0][3] - o[0][1]))
        for ((x0, y0, x1, y1), rows), (w, h, angle) in itertools.product(sorted(out, key=used), ((length, width, 0.0), (width, length, 90.0))):
            left = y1 - y0 - sum(r["h"] + t for r in rows)
            row = next((r for r in rows if r["w"] + t + w <= x1 - x0 and h - r["h"] <= left), None)
            if row is None and w <= x1 - x0 and h <= left:
                rows.append(row := {"w": -t, "h": 0.0, "items": []})
            if row:
                row["items"].append((i, w, angle))
                row["w"] += t + w
                row["h"] = max(row["h"], h)
                break
        else:
            return None
    return out


def draw(project, tub, scale=9):
    """Plan view with a 10 mm grid, for agents and thumbnails. y points up."""
    w, d = tub["width"], tub["depth"]
    scale = min(scale, 1400 / max(w, d))
    size = (int((w + 24) * scale), int((d + 24) * scale))
    at = lambda pts: np.round((np.asarray(pts) * [1, -1] + [w / 2 + 12, d / 2 + 12]) * scale).astype(np.int32)
    img = np.full((size[1], size[0], 3), 250, np.uint8)
    rings = lambda s: [at(g.exterior.coords) for g in getattr(s, "geoms", [s]) if g.area > 0]
    H, fit = project["height"], project["fit"]
    cv2.fillPoly(img, rings(octagon_at(tub, H)), (190, 190, 235))
    for part in parts(project, tub):
        cv2.fillPoly(img, rings(free(part, H, H - 0.01, fit)), (225, 225, 225))
    for shape, z in sorted(cuts(project, tub), key=lambda c: -c[1]):
        g = int(200 - 150 * (H - z) / H)
        cv2.fillPoly(img, rings(shape), (g, g, g))
    for shape in [s for part in parts(project, tub) for s in [n for n, *_ in notches(project, part)] + vents(project, part)]:
        cv2.fillPoly(img, rings(shape.intersection(octagon_at(tub, H))), (250, 250, 250))
        cv2.polylines(img, rings(shape.intersection(octagon_at(tub, H))), True, (90, 90, 90), 1, cv2.LINE_AA)
    for v in range(-10 * int(w // 20), int(w / 2) + 1, 10):
        cv2.line(img, *at([(v, -d / 2 - 3), (v, d / 2)]).tolist(), (205, 205, 205) if v else (150, 150, 150), 1)
        cv2.putText(img, str(v), at([(v - 2, -d / 2 - 8)])[0].tolist(), 0, 0.4, (110, 110, 110), 1, cv2.LINE_AA)
    for v in range(-10 * int(d // 20), int(d / 2) + 1, 10):
        cv2.line(img, *at([(-w / 2 - 3, v), (w / 2, v)]).tolist(), (205, 205, 205) if v else (150, 150, 150), 1)
        cv2.putText(img, str(v), at([(-w / 2 - 10, v - 1)])[0].tolist(), 0, 0.4, (110, 110, 110), 1, cv2.LINE_AA)
    for part in parts(project, tub):
        cv2.polylines(img, rings(free(part, H, 0, fit)), True, (170, 120, 60), 1, cv2.LINE_AA)
    bad = {i["item"] for i in check(project, tub) if i["level"] == "error"}
    for i in project["items"]:
        cv2.polylines(img, rings(pocket(i)), True, (40, 40, 220) if i["id"] in bad else (30, 120, 30), 2, cv2.LINE_AA)
        cv2.putText(img, f"{i['id']} {i['name']} d{i['depth']:g}", at([(i["x"] - 10, i["y"])])[0].tolist(), 0, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img
