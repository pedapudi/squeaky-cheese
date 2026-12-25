"""The container library.

Every container is one shape, a tub: an octagonal prism (a rectangle with clipped
corners) whose walls lean in towards the floor through a bevel. Holders for the
separators stand on the walls ("ribs") and on the floor ("blocks") and obstruct an
insert. Setting corner, bevel and holders to zero gives a plain box.

Coordinates used everywhere: millimetres, origin at the centre of the interior
floor, x along the width, y along the depth, z up.
"""
import json
from pathlib import Path

from shapely.geometry import Polygon, box
from shapely.ops import unary_union

_library = json.loads((Path(__file__).parent / "bins.json").read_text())
BINS = {b["id"]: b for b in _library["bins"]}
SOURCES = _library["sources"]


def octagon(width, depth, corner):
    w, d, c = width / 2, depth / 2, corner
    if c <= 0:
        return box(-w, -d, w, d)
    return Polygon([(w - c, -d), (w, -d + c), (w, d - c), (w - c, d),
                    (-w + c, d), (-w, d - c), (-w, -d + c), (-w + c, -d)])


def bevel_inset(tub, z):
    """How far the wall has moved in at height z, relative to the wall above the bevel."""
    rise = tub.get("bevel_rise", 0)
    return tub.get("bevel_run", 0) * max(0.0, 1 - z / rise) if rise else 0.0


def octagon_at(tub, z, inset=0.0):
    """Tub outline at height z, moved in by `inset` on every face."""
    run = 2 * (bevel_inset(tub, z) + inset)
    # Offsetting all eight faces by t shortens a 45 degree corner clip by t * (2 - sqrt 2).
    corner = tub.get("corner", 0)
    corner = max(0.0, corner - inset * (2 - 2 ** 0.5)) if corner else 0.0
    return octagon(tub["width"] - run, tub["depth"] - run, corner)


def keepouts(tub, grow=0.0):
    """Boxes (polygon, z_top) that an insert must stay out of, `grow` larger than the holders themselves."""
    out = []
    for rib in tub.get("ribs", []):
        horizontal = rib["wall"] in ("front", "back")
        half = (tub["depth"] if horizontal else tub["width"]) / 2
        sign = -1 if rib["wall"] in ("front", "left") else 1
        levels = [(rib["reach"], rib["top"])]
        if "foot_reach" in rib:
            levels.append((rib["foot_reach"], rib["foot_top"]))
        for reach, top in levels:
            u0, u1 = rib["at"] - rib["width"] / 2 - grow, rib["at"] + rib["width"] / 2 + grow
            v0, v1 = sorted((sign * (half - reach - grow), sign * (half + 5)))
            out.append((box(u0, v0, u1, v1) if horizontal else box(v0, u0, v1, u1), top + grow))
    for b in tub.get("blocks", []):
        w, d = b["w"] / 2 + grow, b["d"] / 2 + grow
        out.append((box(b["x"] - w, b["y"] - d, b["x"] + w, b["y"] + d), b["top"] + grow))
    return out


def section(tub, z, inset=0.0):
    """Free cross-section at height z: what an insert may occupy there.

    An insert is lowered in from above, so material at height z passes every height
    above z on the way down. A holder that tops out at `top` therefore blocks all z below it.
    The walls only open upwards, so they need no such treatment.
    """
    holders = [p for p, top in keepouts(tub, inset) if z < top]
    shape = octagon_at(tub, z, inset)
    return shape.difference(unary_union(holders)) if holders else shape
