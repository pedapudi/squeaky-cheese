"""What the web page draws, as plain data: the containers of the catalogue, and the state of one project."""
import functools
from dataclasses import replace

import numpy as np
from shapely import affinity, maximum_inscribed_circle
from shapely.geometry import box

from .arrange import places
from .bins import BINS, CONTAINERS, SOURCES
from .blank import pieces
from .check import issues
from .insert import form, tiers
from .limits import GRAIN
from .printers import PRINTERS
from .project import as_json, item_json

STEP = 5  # each line inside a pocket is this many mm of depth


def rings(shape):
    """The outside of each polygon of a shape, for the page to draw."""
    return [_points(g.exterior) for g in pieces(shape)]


def _points(line):
    return np.round(np.array(line.coords), 3).tolist()


# --- the catalogue ---

def holder_boxes(container):
    """The visible parts of each holder as (name, [x, y, z], [dx, dy, dz], taper), inside its keep-out box. The taper is how
    much further in its left, front, right and back sides are at the top.

    The keep-out sizes are the evidence. Only the split into parts is drawn from the photos: a pair is two
    fins with the separator's slot between them, a ladder the same but raised, a ledge a shelf, a housing one box.
    A gusset block is a pair of thin ribs, one on either side of a strip. A dome is drawn in its own width,
    without the room for the error of its position. Where the walls lean, a holder reaches into the wall and is trimmed.
    """
    out, lean = [], -container.inset(container.height)
    for n, rib in enumerate(container.ribs, 1):
        horizontal = rib["wall"] in ("front", "back")
        half = (container.depth if horizontal else container.width) / 2
        sign = -1 if rib["wall"] in ("front", "left") else 1
        z0 = {"pair": 0, "ladder": 43, "ledge": rib["top"] - 8, "housing": 0}[rib["kind"]]
        single = rib["kind"] in ("ledge", "housing")
        fin = rib["width"] if single else rib["width"] / 3
        spans = [(rib["at"] - rib["width"] / 2, rib["reach"], rib["top"])]
        if not single:
            spans.append((rib["at"] + rib["width"] / 2 - fin, rib["reach"], rib["top"]))
        if "foot_reach" in rib:
            spans += [(u, rib["foot_reach"], rib["foot_top"]) for u, _, _ in spans[:2]]
        for m, (u, reach, top) in enumerate(spans, 1):
            v = min(sign * (half + lean), sign * (half - reach))
            at, size = [u, v], [fin, reach + lean]
            if not horizontal:
                at, size = at[::-1], size[::-1]
            out.append((f"Holder {n}.{m}", [*at, z0], [*size, top - z0], (0, 0, 0, 0)))
    raised = container.obstacles()[-len(container.blocks):] if container.blocks else []
    for n, (b, o) in enumerate(zip(container.blocks, raised), 1):
        width, depth = (b["across"], b["across"]) if b["kind"] == "dome" else (b["w"], b["d"])
        thick = 1.5 if b["kind"] == "gusset" else width
        for m, x in enumerate(sorted({b["x"] - width / 2, b["x"] + width / 2 - thick}), 1):
            out.append((f"{'Dome' if b['kind'] == 'dome' else 'Floor'} {n}" + (f" rib {m}" if thick < width else ""), [x, b["y"] - depth / 2, 0], [thick, depth, b["top"]], o.taper))
    return out


@functools.cache
def catalogue():
    """The container library with what the web page draws: the rim, the free floor and the holders."""
    entry = lambda id, c: {**BINS[id], "rim": rings(c.outline(c.height)), "floor": rings(c.section(0)), "holders": holder_boxes(c), "holders_note": BINS[id]["holders"]}
    return {"sources": SOURCES, "bins": [entry(id, c) for id, c in CONTAINERS.items()]}


# --- one project ---

def state(project):
    """A project as the page shows it. Equal outlines are sent once, and items refer to them by number."""
    outlines = {}
    number = lambda ring: ring and outlines.setdefault(ring, len(outlines))
    items = [{**item_json(i, ("outline", "seen", "sizes")), "sizes": i.sizes, "outline": number(i.outline), "seen": number(i.seen)} for i in project.items]
    container = project.container
    return {**as_json(project), "items": items, "outlines": list(outlines), "printers": PRINTERS, "issues": issues(project),
            "tub": {**vars(container), "nozzle": project.nozzle}, "holders": holder_boxes(container), "views": [_view(insert) for insert in tiers(project)]}


def _view(insert):
    """What the page draws of one insert. Heights are above `base`, where an upper tier stands. Pockets that look the same
    are sent once, around the origin of the item, and the cuts refer to them by number."""
    blank, container, tier = insert.blank, insert.blank.container, insert.name == "upper"
    looks, cuts, widest = [], [], max(container.width, container.depth) / 60
    for item, pocket, slot in zip(insert.items, insert.pockets, insert.slots):
        look = _look(item, _own(item, slot), widest)
        if look not in looks:
            looks.append(look)
        cuts.append({"item": item.id, "look": looks.index(look), "under": _under(insert, item, pocket)})
    notches = [n for pair in insert.notches for n in pair]
    level = lambda z: [r for part in insert.parts for r in rings(part.region(z, 0.0, insert.height).shape)]
    return {"tier": insert.name, "base": container.base, "deep": container.height, "tall": insert.height,
            "follows": insert.project.upper["auto"] if tier else insert.project.auto,
            "seams": insert.way, "parts": len(insert.parts), "labels": insert.labels, "cuts": cuts, "looks": looks,
            "posts": [r for p in blank.post_outlines for r in rings(p)] if blank.seat is not None else [],
            "rim": rings(container.outline(container.height)), "top": level(insert.height - GRAIN), "floor": level(0.0),
            "openings": [rings(n.shape) for n in notches], "undercuts": [rings(n.undercut) for n in notches if n.undercut]}


def _own(item, slot):
    """The slot of an item around the item's own origin. It is the usual one unless a wall cuts it short."""
    usual = form(item).slot
    if slot is None or abs(usual.area - slot.area) < GRAIN:
        return slot and usual
    return affinity.rotate(affinity.translate(slot, -item.x, -item.y), -item.angle, origin=(0, 0))


def _look(item, slot, widest):
    f = form(item)
    other = None if f.convex else form(replace(item, simple=not item.simple))
    return _drawn(f, other, slot, item.depth, widest, item.finger)


@functools.lru_cache(256)
def _drawn(form, other, slot, depth, widest, arrow):
    """A pocket with its slot, a line for each STEP of its depth, the place to grasp it, and its exact and its simple shape if they differ."""
    shape = form.pocket.union(slot) if slot else form.pocket
    lines = int(depth // STEP)
    pitch = min(widest, 0.6 * maximum_inscribed_circle(shape).length / lines) if lines else 0
    exact, simple = sorted((form.pocket, other.pocket), key=lambda p: p.area) if other else (None, None)
    return {"shape": rings(shape), "pocket": rings(form.pocket),
            "lines": [rings(shape.buffer(-pitch * k, join_style="mitre")) for k in range(1, lines + 1)],
            "either": [rings(exact), rings(simple)] if other and simple.area > 1.02 * exact.area else None,
            "grip": [form.grip[0], *form.grip[1]] if arrow else None}


def _under(insert, item, pocket):
    """What a pocket clears on the floor, or None. The hollow, as its width, its height, the height of its roof, the width of
    the flat part of the roof and whether the roof leans to one side only. Then the raised part: its height, and how much further
    in its sides are at the top."""
    low, found = insert.level(item), None
    x0, y0, x1, y1 = pocket.bounds
    raised = insert.blank.container.obstacles()
    for h in insert.blank.hollows:
        a, b, c, d = h.bounds
        if 0 < low - h.apex < 5 and a < x1 and c > x0 and b < y1 and d > y0 and pocket.intersects(box(*h.bounds)):
            if not found or h.apex > found[1] + found[2]:
                one = sum(map(abs, h.slopes)) == 1
                wide = h.rise if one else min(c - a, d - b)
                part = max((o for o in raised if o.kind == h.kind and box(*h.bounds).covers(box(*o.bounds))), key=lambda o: o.top)
                found = wide, h.top, h.rise, wide - 2 * h.rise if h.flat else 0, one, part.top, max(part.taper)
    return found


def allowed(project, id, angle):
    """Where the centre of an item may be at an angle, as rings. A point is allowed if it is inside an odd number of them."""
    insert = next(t for t in tiers(project) if any(i.id == id for i in t.items))
    area = places(insert, project.item(id), angle)
    return [_points(ring) for g in pieces(area) for ring in (g.exterior, *g.interiors)]
