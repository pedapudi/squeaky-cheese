"""The insert: a block shaped to the bin, with a pocket for each item.

An item is an outline in millimetres (long axis on x, centred on the origin) plus where it
sits in the bin and how deep its pocket goes. The insert's top is at z = height.
"""
import cv2
import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold
from shapely import affinity, maximum_inscribed_circle
from shapely.geometry import Point, Polygon, box
from shapely.geometry.polygon import orient

from .bins import keepouts, octagon_at, section

WALL = 1.2   # thinnest wall or floor: three passes of a 0.4 mm nozzle, so it prints solid
FINGER = 20  # width of a finger slot, an adult fingertip with room to move
GAUGE = 15   # height of the fit test ring: above the floor bevel and holder feet of the small bins (10)
BED = 256    # side of the most common large print bed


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
            out.append((finger_slot(item).intersection(section(tub, z, project["fit"] + WALL)), z))
    return out


def _prism(shape, z0, z1):
    # Manifold fills anticlockwise contours only.
    polys = [np.asarray(orient(g).exterior.coords)[:-1] for g in getattr(shape, "geoms", [shape]) if g.area > 0]
    if not polys:
        return Manifold()
    return CrossSection(polys).extrude(z1 - z0).translate((0, 0, z0))


def block(tub, height, inset):
    """The solid that fills the bin to `height`, `inset` away from every bin surface but the floor."""
    levels = sorted({0.0, min(tub.get("bevel_rise", 0), height), height})
    points = [(x, y, z) for z in levels for x, y in octagon_at(tub, z, inset).exterior.coords[:-1]]
    solid = Manifold.hull_points(np.array(points))  # the tub is convex, so its hull is exact
    for holder, top in keepouts(tub, inset):
        solid -= _prism(holder, -1, top if top < height else height + 1)
    return solid


def build(project, tub):
    solid = block(tub, project["height"], project["fit"])
    for shape, z in cuts(project, tub):
        solid -= _prism(shape, z, project["height"] + 1)
    return solid


def gauge(project, tub):
    """A thin ring with the insert's exact outside, to try in the bin before a full print.

    It covers the floor edge, the corners and every separator holder. The walls open upwards,
    so if this part drops in, the rest does too.
    """
    h = min(project["height"], GAUGE)
    inner = project["fit"] + WALL
    open_ends = _prism(section(tub, 0, inner), -1, 0.01) + _prism(section(tub, h, inner), h - 0.01, h + 1)
    return block(tub, h, project["fit"]) - block(tub, h, inner) - open_ends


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
        free = section(tub, max(z, 0), project["fit"] + WALL)
        if not free.contains(p):
            x0, y0, x1, y1 = free.bounds
            out = p.difference(free)
            far = max(free.distance(Point(c)) for g in getattr(out, "geoms", [out]) for c in g.exterior.coords)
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
    if max(x1 - x0, y1 - y0) > BED:
        say("warning", f"The insert is {x1 - x0:.0f} x {y1 - y0:.0f} mm, larger than a {BED} mm print bed. Cut it into parts in the slicer.")
    if project["confidence"] in NOTES:
        say("warning", NOTES[project["confidence"]])
    return issues


def arrange(project, tub):
    """A starting layout: items in rows, longest first. A lone item too long to lie straight goes diagonal."""
    items = sorted(project["items"], key=lambda i: -np.ptp(np.array(i["outline"])[:, 0]))
    if len(items) == 1:
        i = items[0]
        i.update(x=0.0, y=0.0, angle=0.0)
        if not section(tub, max(0, project["height"] - i["depth"]), project["fit"] + WALL).contains(pocket(i)):
            i["angle"] = 45.0
        return
    size = lambda i: np.ptp(np.array(i["outline"]), axis=0) + 2 * i["clearance"]
    if not items:
        return
    room = np.array(section(tub, max(0, project["height"] - max(i["depth"] for i in items)), project["fit"] + WALL).bounds)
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
    cv2.fillPoly(img, rings(section(tub, min(H, tub["insert_height"]) - 0.01, fit)), (225, 225, 225))
    for shape, z in sorted(cuts(project, tub), key=lambda c: -c[1]):
        g = int(200 - 150 * (H - z) / H)
        cv2.fillPoly(img, rings(shape), (g, g, g))
    for v in range(-10 * int(w // 20), int(w / 2) + 1, 10):
        cv2.line(img, *at([(v, -d / 2 - 3), (v, d / 2)]).tolist(), (205, 205, 205) if v else (150, 150, 150), 1)
        cv2.putText(img, str(v), at([(v - 2, -d / 2 - 8)])[0].tolist(), 0, 0.4, (110, 110, 110), 1, cv2.LINE_AA)
    for v in range(-10 * int(d // 20), int(d / 2) + 1, 10):
        cv2.line(img, *at([(-w / 2 - 3, v), (w / 2, v)]).tolist(), (205, 205, 205) if v else (150, 150, 150), 1)
        cv2.putText(img, str(v), at([(-w / 2 - 10, v - 1)])[0].tolist(), 0, 0.4, (110, 110, 110), 1, cv2.LINE_AA)
    cv2.polylines(img, rings(section(tub, 0, fit)), True, (170, 120, 60), 1, cv2.LINE_AA)
    bad = {i["item"] for i in check(project, tub) if i["level"] == "error"}
    for i in project["items"]:
        cv2.polylines(img, rings(pocket(i)), True, (40, 40, 220) if i["id"] in bad else (30, 120, 30), 2, cv2.LINE_AA)
        cv2.putText(img, f"{i['id']} {i['name']} d{i['depth']:g}", at([(i["x"] - 10, i["y"])])[0].tolist(), 0, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
    return img
