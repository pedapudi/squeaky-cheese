"""A printed measuring kit, for reading a container without calipers: python -m squeaky_cheese.kit [file.3mf]

Three sliding sticks measure from wall to wall and between holders, and a card measures the holders and floor strips.

A stick is two bars side by side. Each ends in a foot as wide as both bars, so that both ends touch on the same line.
The lower bar has a mark every 2 mm. On the upper bar, ten steps of 1.8 mm make a vernier: the line that meets a mark
tells how far the 0 has passed the last mark, in steps of 0.2 mm.
"""
import sys

import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from .insert import to_trimesh

BAR, THICK, FOOT = 12, 5, 3  # width and thickness of a bar, and length of its foot
PLAY = 0.25    # between the two bars, so that they slide but stay where they are set
RIDGE = 1.5    # height of the 45 degree ridge that keeps the bars level with each other
MARK, STEP, LINES = 2.0, 1.8, 10  # spacing of the marks and of the vernier lines
ZERO = 3.5  # from the inner end of the upper bar to the 0 of its vernier, so that the digit has material around it
LINE, DEEP = 0.8, 0.6  # width and depth of an engraved line: open enough for a 0.6 mm nozzle
STICKS = (62, 104, 225)  # bar lengths; together they reach every size in docs/measure.md
LOW, HIGH, SLOT = 11, 17, 60  # card: the slot narrows from HIGH to LOW mm over this length, around a 14 mm holder
STRIPS = np.arange(1, 5.5, 0.5)  # card: heights of the notches for the floor strips

SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg"}


def number(n, x, y, w=3.4, h=5.6):
    """The digits of n as seven-segment shapes, centred on x with their feet at y."""
    t, digits = LINE, str(n)
    bars = {"a": (0, h - t, w, h), "g": (0, (h - t) / 2, w, (h + t) / 2), "d": (0, 0, w, t),
            "f": (0, h / 2, t, h), "b": (w - t, h / 2, w, h), "e": (0, 0, t, h / 2), "c": (w - t, 0, w, h / 2)}
    pitch = w + 1.2
    left = x - (len(digits) * pitch - 1.2) / 2
    return unary_union([affinity.translate(box(*bars[s]), left + k * pitch, y) for k, d in enumerate(digits) for s in SEGMENTS[d]])


def plate(shape, z0, z1):
    """The shape between two heights. Holes run clockwise, so they stay open."""
    rings = [np.asarray(r.coords)[:-1] for g in map(orient, getattr(shape, "geoms", [shape])) for r in (g.exterior, *g.interiors)]
    return CrossSection(rings).extrude(z1 - z0).translate((0, 0, z0))


def along(points):
    return Manifold.hull_points(np.array(points, float))


def reach(length):
    """Shortest and longest size that a stick with bars of this length can read."""
    return length + FOOT + 0.5, 2 * length - ZERO - 0.5 - LINES * STEP


def marks(length):
    """The marks on the lower bar as (number, x). The number is the size of the stick when the vernier's 0 stands at x."""
    zero = length - ZERO  # distance of the 0 from the outer face of the upper bar
    first = np.ceil((zero + FOOT + 1) / MARK) * MARK
    return [(int(value), value - zero) for value in np.arange(first, zero + length - 0.4, MARK)]


def lines(length, size):
    """The vernier lines on the upper bar as (step, x) with the stick set to a size."""
    return [(k, size - length + ZERO + k * STEP) for k in range(LINES + 1)]


def slot(width):
    """Where along the card the slot has this width."""
    return 24 + (width - LOW) * SLOT / (HIGH - LOW)


def bars(length, size):
    """The two bars of a stick, set to a size."""
    top, wide = BAR + PLAY, 2 * BAR + PLAY
    ridge = lambda y, x0, x1: along([(x, yy, z) for x in (x0, x1) for yy, z in ((y, THICK / 2 - RIDGE), (y, THICK / 2 + RIDGE), (y - RIDGE, THICK / 2))])
    lower = plate(unary_union([box(0, 0, length, BAR), box(0, 0, FOOT, wide)]), 0, THICK) - ridge(BAR, FOOT, length + 1)
    scale = [box(x - LINE / 2, BAR - (4 if n % 10 == 0 else 2.5), x + LINE / 2, BAR + 1) for n, x in marks(length)]
    scale += [number(n, x, 1.2) for n, x in marks(length) if n % 20 == 0 and FOOT + 6 < x < length - 6]
    start = size - length
    upper = plate(unary_union([box(start, top, size, wide), box(size - FOOT, 0, size, wide)]), 0, THICK) + ridge(top, start, size - FOOT)
    vernier = [box(x - LINE / 2, top - 1, x + LINE / 2, top + (4 if k % 5 == 0 else 2.5)) for k, x in lines(length, size)]
    vernier += [number(k // 5, x, top + 4.8) for k, x in lines(length, size) if k % 5 == 0]
    engrave = lambda solid, shapes: solid - plate(unary_union(shapes), THICK - DEEP, THICK + 1)
    # A squeezed first layer must not touch the wall before the foot does.
    ease = lambda x, way: along([(x + dx, y, z) for y in (-1, wide + 1) for dx, z in ((-way, 0.5), (0, 0.5), (way * 0.5, 0), (way * 0.5, -1), (-way, -1))])
    return engrave(lower, scale) - ease(0, 1), engrave(upper, vernier) - ease(size, -1)


def card():
    """A card with a narrowing slot that reads the width of a holder, and notches that read the height of a floor strip."""
    long, tall, mid = SLOT + 24, 46, 28
    x = slot
    opening = Polygon([(x(LOW), mid - LOW / 2), (x(HIGH) + 1, mid - HIGH / 2 - 0.05), (x(HIGH) + 1, mid + HIGH / 2 + 0.05), (x(LOW), mid + LOW / 2)])
    notches = [box(3 + 9 * k, -1, 9 + 9 * k, h) for k, h in enumerate(STRIPS)]
    drawn = [number(int(h), 6 + 9 * k, 6.5) for k, h in enumerate(STRIPS) if h % 1 == 0]
    for width in np.arange(LOW + 0.5, HIGH, 0.5):
        drawn.append(box(x(width) - LINE / 2, mid, x(width) + LINE / 2, mid + width / 2 + (4 if width % 1 == 0 else 2.5)))
        if width % 2 == 0:
            drawn.append(number(int(width), x(width), 39.8))
    return plate(box(0, 0, long, tall).difference(unary_union([opening, *notches])), 0, 3) - plate(unary_union(drawn), 3 - DEEP, 4)


def kit():
    """Every piece by name, laid out for printing."""
    out, x, y = {"card": card()}, 0, 50
    for length in STICKS:
        if length == STICKS[-1]:
            x, y = 0, y + 34
        lower, upper = bars(length, length + 8)
        out[f"stick {length} lower"], out[f"stick {length} upper"] = lower.translate((x, y, 0)), upper.translate((x, y + 3, 0))
        x += length + 14
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "measuring-kit.3mf"
    trimesh.Scene({name: to_trimesh(solid) for name, solid in kit().items()}).export(path)
    print(path)


if __name__ == "__main__":
    main()
