"""An object before it has a place: its outline from above and its height, from typed sizes or from a photo.

An object of typed sizes is a rectangle, a circle or a hexagon with a height. It can lie flat, stand on its long edge or stand on end.
"""
import math
from dataclasses import replace

import numpy as np
from shapely import affinity
from shapely.geometry import Polygon

from . import photo
from .limits import FINGER, WALL
from .project import Item, find

ASSUMED = 10.0  # height in mm of a traced object until a person gives it. It is a guess, which check() reports


def ring(shape, digits=3):
    """The corners of a polygon as an item keeps them."""
    return tuple(map(tuple, np.round(np.array(shape.exterior.coords)[:-1], digits).tolist()))


def slotted(length, width):
    """Whether an object usually gets a finger slot. A short one gets none, because the slot would take away the pocket that holds it."""
    return max(length, width) >= 2 * FINGER


# --- typed sizes ---

def body(shape, length, width, thickness, corner, stands="flat"):
    """The outline from above and the height of a body in one of its positions.

    A cylinder or hexagon is upright when "flat", as it was entered, and lies on its side on "edge".
    """
    if shape == "rectangle":
        high, low = max(length, width), min(length, width)
        a, b, tall = {"flat": (high, low, thickness), "edge": (high, thickness, low), "end": (low, thickness, high)}[stands]
    elif stands == "flat":
        corners, radius = (96, length / 2) if shape == "circle" else (6, length / math.sqrt(3))
        turns = [2 * math.pi * k / corners for k in range(corners)]
        return Polygon([(radius * math.cos(t), radius * math.sin(t)) for t in turns]), thickness
    else:
        a, b, tall = thickness, length if shape == "circle" else 2 * length / math.sqrt(3), length
    a, b = max(a, b), min(a, b)
    r = min(corner, 0.49 * b)
    return Polygon([(a / 2 - r, b / 2 - r), (r - a / 2, b / 2 - r), (r - a / 2, r - b / 2), (a / 2 - r, r - b / 2)]).buffer(r), tall


def typed(id, name, shape, length, width, thickness, corner, depth=None):
    """An item of typed sizes. One without a thickness is an open compartment for loose parts, `depth` deep."""
    sizes = shape, length, width or length, thickness, corner
    outline, _ = body(*sizes)
    item = Item(id, name, ring(outline), thickness or depth, depth or thickness, auto=not depth, is_new=True, assumed=not thickness)
    return replace(item, finger=slotted(*item.size), sizes=sizes, stands="flat") if thickness else item


def stood(item, stands):
    """An item of typed sizes in another position, with a depth that follows from its new height."""
    outline, tall = body(*item.sizes, stands)
    item = replace(item, stands=stands, outline=ring(outline), thickness=tall, depth=tall, auto=True)
    return replace(item, finger=slotted(*item.size))


def positions(item, container):
    """The item in every different position that fits under the lid."""
    out = {}
    for stands in ("flat", "edge", "end") if item.sizes[0] == "rectangle" else ("flat", "edge"):
        i = stood(item, stands)
        if i.thickness + WALL <= container.insert_height:
            out.setdefault(tuple(round(v, 1) for v in (*i.size, i.thickness)), i)
    return list(out.values())


# --- photos ---

def straightened(photograph, seen, thickness, profile, length=None, width=None):
    """The outline laid straight at its true size, from the outline seen in the photo and any measured length and width.
    Returns it with the length and width that the photo alone gives."""
    camera = photograph["calibration"]["camera"]
    seen = Polygon(seen)
    shape, long, wide = photo.straighten(photo.remove_parallax(seen, camera, thickness, profile) if camera else seen)
    kx = length / long if length else 1
    ky = width / wide if width else (kx if not camera else 1)
    return affinity.scale(shape, kx, ky, origin=(0, 0)), long, wide


def corrected(item, photos):
    """A traced item with its outline worked out again, after its thickness, its profile or the scale of its photo changed."""
    shape, _, _ = straightened(find(photos, item.photo, "photo"), item.seen, item.thickness, item.profile, **item.measured)
    return replace(item, outline=ring(shape))
