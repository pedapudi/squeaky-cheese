"""The insert: a block shaped to the bin, with a pocket for each item.

An item is an outline in millimetres (long axis on x, centred on the origin) plus where it
sits in the bin and how deep its pocket goes. The insert's top is at z = height.

It prints standing on its floor without supports: every face that looks down slopes at 45
degrees or steeper, and starts from solid material.
"""
import math

import cv2
import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold
from shapely import affinity, maximum_inscribed_circle
from shapely.geometry import Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points, unary_union

from .bins import keepouts, octagon_at

WALL = 1.2   # thinnest wall or floor: three passes of a 0.4 mm nozzle, so it prints solid
FINGER = 20  # width of a finger slot, an adult fingertip with room to move
GAUGE = 15   # height of the fit test ring: above the floor bevel and holder feet of the small bins (10)
BED = 256    # side of the most common large print bed
HAND = 60    # width of a notch for three fingers, for inserts too wide to lift with one hand
SPAN = 120   # the widest insert that one hand lifts, thumb on one side and finger on the other
GRIP = 13    # depth of a finger notch, the thickness of an adult fingertip
HOOK = 5     # how far the undercut of a notch reaches under the insert, to lift with the pad of the finger
LIP = 10     # insert above the undercut, thick enough to lift by
VENT, PITCH = 10, 80  # air holes, diameter and spacing: 1.2% of the area, see test_air_can_get_under_the_insert
ROUND = 8    # radius of the upright corners. A print starts to peel off the bed at its corners, sharp ones first
ARC = 8      # segments in a quarter circle, within 0.04 mm of a true arc at the largest radius here
TAB = (8, 0.4)  # radius and thickness of the tabs that hold the corners on the bed: two layers, cut off with a knife


def outline(tub, z, inset=0.0):
    """The insert's outside at height z: the tub, with rounded corners and no slope that needs support."""
    # The bevel moves a corner face in by sqrt 2 times as much as a wall, so 45 degrees there needs this much height.
    rise = max(tub.get("bevel_rise", 0), 2 ** 0.5 * tub.get("bevel_run", 0))
    return octagon_at({**tub, "bevel_rise": rise}, z, inset).buffer(-ROUND, join_style="mitre").buffer(ROUND, quad_segs=ARC)


def cavities(tub, height, inset):
    """Room for each separator holder, as (bounds, top, bounds of the ridge, height of the ridge).

    Above `top` the cavity closes with a 45 degree roof, because a flat ceiling would need support. Next to a wall the
    roof rises towards the wall; over a holder on the floor it is a gable. A roof that would leave less than WALL
    of insert above it is left out, and the cavity is open at the top.
    """
    out = []
    for shape, top in keepouts(tub, inset):
        x0, y0, x1, y1 = b = shape.bounds
        w, d = tub["width"] / 2, tub["depth"] / 2
        if x1 > w and x0 > -w: ridge, rise = (x1, y0, x1, y1), x1 - x0
        elif x0 < -w and x1 < w: ridge, rise = (x0, y0, x0, y1), x1 - x0
        elif y1 > d and y0 > -d: ridge, rise = (x0, y1, x1, y1), y1 - y0
        elif y0 < -d and y1 < d: ridge, rise = (x0, y0, x1, y0), y1 - y0
        elif x1 - x0 < y1 - y0: ridge, rise = ((x0 + x1) / 2, y0, (x0 + x1) / 2, y1), (x1 - x0) / 2
        else: ridge, rise = (x0, (y0 + y1) / 2, x1, (y0 + y1) / 2), (y1 - y0) / 2
        out.append((b, math.inf if top + rise + WALL > height else top, ridge, rise))
    return out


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
            out.append((finger_slot(item).intersection(free(tub, project["height"], z, project["fit"] + WALL)), z))
    return out


def notches(project, tub):
    """Two notches at the edge to lift the insert by, one the other's mirror image through the centre so that it rises level.

    Each is (outline, outline of the undercut). They take the room that the pockets and separator holders leave, on two
    opposite walls or corners. An undercut comes before width, and both give way when room is short. The best pair is the one that fingers can press squarely, then the closest together.
    """
    if not project.get("notches", True):
        return []
    H, w, d = project["height"], tub["width"] / 2, tub["depth"] / 2
    hooks = (HOOK, 0) if H - LIP - HOOK >= GRIP else (0,)
    sizes = (FINGER,) if 2 * min(w, d) <= SPAN else (HAND, FINGER)
    return next(filter(None, (_notch_pair(project, tub, size / 2, hook) for hook in hooks for size in sizes)), [])


def _notch_pair(project, tub, half, hook):
    H, fit = project["height"], project["fit"]
    w, d, c = tub["width"] / 2, tub["depth"] / 2, tub.get("corner", 0)
    # (direction, distance from the centre, offset of the face's middle, room to slide along the face)
    faces = [(0, w, 0, d - c - half), (90, d, 0, w - c - half)]
    if half - c / 2 ** 0.5 <= 2:  # a notch much wider than the corner's face would cut the corner off
        faces += [(45, (w + d - c) / 2 ** 0.5, (d - w) / 2 ** 0.5, 0), (135, (w + d - c) / 2 ** 0.5, (w - d) / 2 ** 0.5, 0)]
    holders = [box(*b) for b, *_ in cavities(tub, H, fit)]
    roof = H - LIP  # the undercut ends here, and below roof - HOOK it has its full depth
    pairs = []
    for angle, far, middle, slide in faces:
        taken = []
        for turn in (angle, angle + 180):
            for shape, z in [(h, 0) for h in holders] + cuts(project, tub):
                reach = GRIP + (hook if z < roof + WALL else 0) + WALL
                near = affinity.rotate(shape, -turn, origin=(0, 0)).intersection(box(far - reach, -999, 999, 999))
                if near.area > 0:
                    _, v0, _, v1 = near.bounds
                    taken.append((v0 - half - WALL, v1 + half + WALL))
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
    place = lambda p, turn: p and affinity.rotate(p, turn, origin=(0, 0))
    return [(place(notch, turn), place(under, turn), turn) for turn in (angle, angle + 180)]


def vents(project, tub):
    """Air holes from the top to the floor, evenly spaced, each moved to the nearest place where it leaves full walls.

    A hole may open in the floor of a pocket. It stays out of open compartments, whose loose parts would fall through.
    """
    if not project.get("vents", True):
        return []
    r, H = VENT / 2, project["height"]
    room = free(tub, H, 0, project["fit"] + WALL + r)
    for notch, under, _ in notches(project, tub):
        room = room.difference(unary_union([notch, under] if under else [notch]).buffer(WALL + r))
    for item in project["items"]:
        shape = unary_union([p for p, _ in cuts({**project, "items": [item]}, tub)])
        room = room.difference((shape.boundary if item.get("thickness") else shape).buffer(WALL + r))
    out = []
    nx, ny = (max(1, round(tub[k] / PITCH)) for k in ("width", "depth"))
    for i in range(nx):
        for j in range(ny):
            want = Point(((i + 0.5) / nx - 0.5) * tub["width"], ((j + 0.5) / ny - 0.5) * tub["depth"])
            if not room.is_empty:
                at = nearest_points(room, want)[0]
                out.append(at.buffer(r, quad_segs=ARC))
                room = room.difference(at.buffer(VENT + WALL))
    return out


def _prism(shape, z0, z1):
    # Manifold fills anticlockwise contours only.
    polys = [np.asarray(orient(g).exterior.coords)[:-1] for g in getattr(shape, "geoms", [shape]) if g.area > 0]
    if not polys:
        return Manifold()
    return CrossSection(polys).extrude(z1 - z0).translate((0, 0, z0))


def block(tub, height, inset):
    """The solid that fills the bin to `height`, `inset` away from every bin surface but the floor."""
    rise = max(tub.get("bevel_rise", 0), 2 ** 0.5 * tub.get("bevel_run", 0))
    levels = sorted({0.0, min(rise, height), height})
    points = [(x, y, z) for z in levels for x, y in outline(tub, z, inset).exterior.coords[:-1]]
    solid = Manifold.hull_points(np.array(points))  # the outside is convex, so its hull is exact
    for b, top, ridge, rise in cavities(tub, height, inset):
        solid -= _prism(box(*b), -1, min(top, height + 1))
        if top < height:
            solid -= _hull(b, top, ridge, top + rise)
    return solid


def _hull(low, z0, high, z1):
    return Manifold.hull_points(np.array([(x, y, z) for (x0, y0, x1, y1), z in ((low, z0), (high, z1)) for x in (x0, x1) for y in (y0, y1)], float))


def build(project, tub):
    H = project["height"]
    solid = block(tub, H, project["fit"])
    for shape, z in cuts(project, tub):
        solid -= _prism(shape, z, H + 1)
    for notch, under, turn in notches(project, tub):
        solid -= _prism(notch, -1, H + 1)
        if under:
            x0, y0, x1, y1 = affinity.rotate(under, -turn, origin=(0, 0)).bounds
            b, z = (x0, y0, x1, y1), H - LIP - HOOK
            solid -= (_hull(b, -1, b, z) + _hull(b, z, (x1, y0, x1, y1), z + x1 - x0)).rotate((0, 0, turn))
    for hole in vents(project, tub):
        solid -= _prism(hole, -1, H + 1)
    return solid


def tabs(solid, project, tub):
    """The solid with thin round tabs at its corners, which hold them on the print bed while the plastic shrinks."""
    radius, thick = TAB
    corners = octagon_at(tub, 0, project["fit"]).exterior.coords[:-1]
    # The tabs reach 0.3 mm under the edge, enough to fuse with it.
    ring = unary_union([Point(c).buffer(radius) for c in corners]).difference(outline(tub, 0, project["fit"] + 0.3))
    return solid + _prism(ring, 0, thick)


def gauge(project, tub):
    """A thin ring with the insert's exact outside, to try in the bin before a full print.

    It covers the floor edge, the corners and every separator holder on the walls. The walls open upwards,
    so if this part drops in, the rest does too.
    """
    h = min(project["height"], GAUGE)
    inner = project["fit"] + WALL
    bare = {**tub, "blocks": []}  # holders in the middle of the floor are inside the ring
    open_ends = _prism(free(bare, h, 0, inner), -1, 0.01) + _prism(free(bare, h, h, inner), h - 0.01, h + 1)
    return block(tub, h, project["fit"]) - block(bare, h, inner) - open_ends


def to_trimesh(solid):
    m = solid.to_mesh()
    return trimesh.Trimesh(np.asarray(m.vert_properties)[:, :3], np.asarray(m.tri_verts), process=False)


NOTES = {
    "photo-measured": "The positions of the separator holders were measured on a catalog photo and may be off by about 3 mm. Print the fit gauge before the insert.",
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
    placed = [(i, pocket(i)) for i in project["items"]]
    for n, (item, p) in enumerate(placed):
        z = H - item["depth"]
        if z < WALL:
            say("error", f"{item['name']}: pocket is {item['depth']:.1f} mm deep. The most this insert allows is {H - WALL:.1f} mm.", item)
        room = free(tub, H, max(z, 0), project["fit"] + WALL)
        if not room.contains(p):
            x0, y0, x1, y1 = room.bounds
            out = p.difference(room)
            far = max(room.distance(Point(c)) for g in getattr(out, "geoms", [out]) for c in g.exterior.coords)
            say("error", f"{item['name']}: pocket cuts {far:.1f} mm into the outer wall, a corner or a separator holder. "
                         f"At its floor (z = {z:.1f}) the free area spans {x1 - x0:.1f} x {y1 - y0:.1f} mm.", item)
        for other, q in placed[n + 1:]:
            gap = p.distance(q)
            if gap < WALL:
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
    x0, y0, x1, y1 = octagon_at(tub, H, project["fit"]).bounds
    if max(x1 - x0, y1 - y0) + 2 * TAB[0] * project.get("tabs", True) > BED:
        say("warning", f"The insert is {x1 - x0:.0f} x {y1 - y0:.0f} mm, larger than a {BED} mm print bed. Cut it into parts in the slicer.")
    if project.get("notches", True) and not notches(project, tub):
        say("warning", f"There is no room for the finger notches that lift the insert out. Leave {FINGER} x {GRIP} mm free at two opposite walls or corners.")
    if project["confidence"] in NOTES:
        say("warning", NOTES[project["confidence"]])
    return issues


def arrange(project, tub):
    """A starting layout: items in rows, longest first. A lone item too long to lie straight goes diagonal."""
    items = sorted(project["items"], key=lambda i: -np.ptp(np.array(i["outline"])[:, 0]))
    if len(items) == 1:
        i = items[0]
        i.update(x=0.0, y=0.0, angle=0.0)
        if not free(tub, project["height"], max(0, project["height"] - i["depth"]), project["fit"] + WALL).contains(pocket(i)):
            i["angle"] = 45.0
        return
    size = lambda i: np.ptp(np.array(i["outline"]), axis=0) + 2 * i["clearance"]
    if not items:
        return
    room = np.array(free(tub, project["height"], max(0, project["height"] - max(i["depth"] for i in items)), project["fit"] + WALL).bounds)
    width = room[2] - room[0]
    rows = []
    for i in items:
        w, h = size(i)
        row = next((r for r in rows if r["w"] + WALL + w <= width), None)
        if row is None:
            rows.append(row := {"w": -WALL, "h": 0, "items": []})
        row["items"].append(i)
        row["w"] += WALL + w
        row["h"] = max(row["h"], h)
    y = -(sum(r["h"] for r in rows) + WALL * (len(rows) - 1)) / 2
    for r in rows:
        x = -r["w"] / 2
        for i in r["items"]:
            w, _ = size(i)
            i.update(x=round(float(x + w / 2), 2), y=round(float(y + r["h"] / 2), 2), angle=0.0)
            x += w + WALL
        y += r["h"] + WALL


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
    cv2.fillPoly(img, rings(free(tub, H, H - 0.01, fit)), (225, 225, 225))
    for shape, z in sorted(cuts(project, tub), key=lambda c: -c[1]):
        g = int(200 - 150 * (H - z) / H)
        cv2.fillPoly(img, rings(shape), (g, g, g))
    for shape in [n for n, *_ in notches(project, tub)] + vents(project, tub):
        cv2.fillPoly(img, rings(shape.intersection(octagon_at(tub, H))), (250, 250, 250))
        cv2.polylines(img, rings(shape.intersection(octagon_at(tub, H))), True, (90, 90, 90), 1, cv2.LINE_AA)
    for v in range(-10 * int(w // 20), int(w / 2) + 1, 10):
        cv2.line(img, *at([(v, -d / 2 - 3), (v, d / 2)]).tolist(), (205, 205, 205) if v else (150, 150, 150), 1)
        cv2.putText(img, str(v), at([(v - 2, -d / 2 - 8)])[0].tolist(), 0, 0.4, (110, 110, 110), 1, cv2.LINE_AA)
    for v in range(-10 * int(d // 20), int(d / 2) + 1, 10):
        cv2.line(img, *at([(-w / 2 - 3, v), (w / 2, v)]).tolist(), (205, 205, 205) if v else (150, 150, 150), 1)
        cv2.putText(img, str(v), at([(-w / 2 - 10, v - 1)])[0].tolist(), 0, 0.4, (110, 110, 110), 1, cv2.LINE_AA)
    cv2.polylines(img, rings(free(tub, H, 0, fit)), True, (170, 120, 60), 1, cv2.LINE_AA)
    bad = {i["item"] for i in check(project, tub) if i["level"] == "error"}
    for i in project["items"]:
        cv2.polylines(img, rings(pocket(i)), True, (40, 40, 220) if i["id"] in bad else (30, 120, 30), 2, cv2.LINE_AA)
        cv2.putText(img, f"{i['id']} {i['name']} d{i['depth']:g}", at([(i["x"] - 10, i["y"])])[0].tolist(), 0, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img
