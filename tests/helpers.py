"""Projects made in one line, and measures of what would be printed."""
import functools
from dataclasses import replace

import numpy as np
import shapely
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from squeaky_cheese import solid
from squeaky_cheese.arrange import arranged
from squeaky_cheese.bins import CONTAINERS
from squeaky_cheese.blank import pieces, usual_gap, usual_nozzle
from squeaky_cheese.insert import tiers
from squeaky_cheese.limits import BRIDGE
from squeaky_cheese.project import Item, Project

WIDE = (325, 320, 320)  # a bed that takes every organizer bin in one part
TIERS = {"height": 10, "auto": True}


def item(length=40, width=20, **kw):
    """A rectangular object."""
    corners = tuple(box(-length / 2, -width / 2, length / 2, width / 2).exterior.coords)[:-1]
    return Item(**{"id": "i1", "name": "bar", "outline": corners, "thickness": 20, "depth": 20, **kw})


def copies(count, length, width, thickness, **kw):
    return tuple(item(length, width, id=f"i{n}", thickness=thickness, auto=True, **kw) for n in range(count))


def project(bin="low-profile-small", items=(), nozzle=None, height=None, **kw):
    c = CONTAINERS[bin]
    height = min(height or c.insert_height, c.insert_height)
    return Project("test", "Test", bin, height, **{"fit": usual_gap(c), "nozzle": nozzle or usual_nozzle(c), "items": tuple(items), **kw})


def boards(bin, count, nozzle=0.8, **kw):
    """Circuit boards that stand on end, arranged by the program."""
    return arranged(project(bin, copies(count, 17.8, 4.6, 22.5), nozzle, auto=True, bed=WIDE, **kw))


def built(p, make=solid.build):
    """Every part of every tier as (insert, part, solid)."""
    return [(insert, part, make(insert, part)) for insert in tiers(p) for part in insert.parts]


@functools.lru_cache(4)
def bare(bin, nozzle, height=None):
    """The parts of an insert without pockets."""
    return built(project(bin, nozzle=nozzle, height=height, bed=WIDE))


def area(solid, z):
    """What a layer at this height covers. A ring inside another one is a hole, and one inside a hole is solid again."""
    return shapely.symmetric_difference_all([Polygon(r).buffer(0) for r in solid.slice(z).to_polygons() if len(r) > 2])


def filled(shape):
    """A shape without its holes."""
    return unary_union([Polygon(g.exterior) for g in pieces(shape)])


def widest_bridge(bin):
    """The hollows over the pads in the full-height bins are the only ones that are wider than BRIDGE."""
    c = CONTAINERS[bin]
    return max([BRIDGE, *(min(b["w"], b["d"]) + 2 * usual_gap(c) for b in c.blocks if b["kind"] == "pad")])


def unsupported(solid, layer, bridge):
    """What each layer reaches past the one below by more than a 45 degree slope or a short bridge allows, as (height, area)."""
    heights = np.arange(0.01, solid.bounding_box()[5], layer)
    cuts, out = [area(solid, z) for z in heights], []
    for z, below, above in zip(heights[1:], cuts, cuts[1:]):
        held = below.buffer(layer + 0.02, join_style="mitre")
        for g in pieces(above.difference(held)):
            x0, y0, x1, y1 = g.bounds
            free = g.exterior.difference(held.buffer(0.06))
            # A bridge may have one open end, such as where the hollow over a pad ends at the cut face of half an insert
            end = free.length <= bridge + 0.1 and free.minimum_rotated_rectangle.area < 2 * free.length
            held_up = min(x1 - x0, y1 - y0) <= bridge + 0.1 and (free.length < 0.1 * g.exterior.length or end)
            if g.area > 0.01 and not held_up:
                out.append((float(z), g.area))
    return out
