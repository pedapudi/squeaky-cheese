"""The container library.

Every container is one shape: a rectangle with clipped corners, whose walls lean in towards the floor through a bevel.
Holders for the separators stand on the walls ("ribs"). They and the raised features of the floor ("blocks") obstruct an
insert. Setting corner, bevel and holders to zero gives a plain box.

Coordinates used everywhere: millimetres, origin at the centre of the interior floor, x along the width, y along the depth, z up.
"""
import json
import math
from dataclasses import dataclass, replace
from pathlib import Path

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from .limits import HANG

CLIP = 2 - 2 ** 0.5  # moving all eight faces in by 1 shortens the leg of a 45 degree corner by this much


def octagon(width, depth, corner):
    w, d, c = width / 2, depth / 2, corner
    if c <= 0:
        return box(-w, -d, w, d)
    return Polygon([(w - c, -d), (w, -d + c), (w, d - c), (w - c, d), (-w + c, d), (-w, d - c), (-w, -d + c), (-w + c, -d)])


@dataclass(frozen=True)
class Obstacle:
    """Something that an insert must stay out of, from the floor up to `top`."""
    bounds: tuple
    top: float
    kind: str
    taper: tuple = (0, 0, 0, 0)  # how much further in each of the bounds is at the top than on the floor

    def shape(self, grow=0.0, z=0.0):
        """Its outline at height z. A dome is round at the top, so in its last HANG it gets narrower by at least what is climbed."""
        x0, y0, x1, y1 = (v + s * t * min(z / self.top, 1) for v, s, t in zip(self.bounds, (1, 1, -1, -1), self.taper))
        if self.kind == "dome":
            return Point((x0 + x1) / 2, (y0 + y1) / 2).buffer((x1 - x0) / 2 + grow - max(z - max(self.top - HANG, 0), 0), quad_segs=8)
        return box(x0 - grow, y0 - grow, x1 + grow, y1 + grow)


@dataclass(frozen=True, eq=False)
class Container:
    """The inside of a container. The fields are those of "tub" in bins.json."""
    width: float          # between the walls just above the floor bevel
    depth: float
    height: float         # from the floor to the rim
    insert_height: float  # the highest point that a layout gives an insert or an object under the closed lid
    spare: float = 0.0    # how far above insert_height still fits. The page warns beyond that
    corner: float = 0.0   # leg of the 45 degree corner clip
    bevel_run: float = 0.0   # how far the floor bevel comes in on each side
    bevel_rise: float = 0.0  # and how high it reaches
    lean: float = 0.0     # degrees by which the walls lean outwards above the bevel
    gap: float | None = None  # to the walls, for a container that was tried with a printed part
    ribs: tuple = ()      # separator holders and slide housings on the walls
    blocks: tuple = ()    # raised parts of the floor
    half: bool = False    # an insert fills only the left half, so that two stand side by side. The bin is the same from both ends, so one shape fits both halves
    base: float = 0.0     # height of this floor above that of the real container, for the space over a lower insert

    def inset(self, z):
        """How far the walls have moved in at height z from where they are just above the bevel. Negative where they lean outwards."""
        if z > self.bevel_rise:
            return (self.bevel_rise - z) * math.tan(math.radians(self.lean))
        return self.bevel_run * (1 - z / self.bevel_rise) if self.bevel_rise else 0.0

    def outline(self, z, inset=0.0):
        """The walls at height z, moved in by `inset` on every face. The clipped corners lean like the walls."""
        moved = self.inset(z)
        run = 2 * (moved + inset)
        corner = max(0.0, self.corner - (inset + min(moved, 0.0)) * CLIP) if self.corner else 0.0
        return octagon(self.width - run, self.depth - run, corner)

    def above(self, z):
        """What is left above height z of a container without holders, as a container of its own with its floor at z."""
        rest = replace(self, base=self.base + z, height=self.height - z, insert_height=self.insert_height - z, ribs=(), blocks=())
        if z < self.bevel_rise:
            return replace(rest, bevel_run=self.bevel_run * (1 - z / self.bevel_rise), bevel_rise=self.bevel_rise - z)
        wider = -self.inset(z)
        return replace(rest, bevel_run=0.0, bevel_rise=0.0, width=self.width + 2 * wider, depth=self.depth + 2 * wider,
                       corner=self.corner + wider * CLIP if self.corner else 0.0)

    def obstacles(self):
        """Every obstacle. One on a wall reaches 5 mm into the wall, which may lean or be misplaced."""
        out = []
        for rib in self.ribs:
            horizontal = rib["wall"] in ("front", "back")
            half = (self.depth if horizontal else self.width) / 2
            sign = -1 if rib["wall"] in ("front", "left") else 1
            # The recess for a slide housing is open at the top. Its height is uncertain, and nothing is lost by the extra room.
            levels = [(rib["reach"], math.inf if rib["kind"] == "housing" else rib["top"])]
            if "foot_reach" in rib:
                levels.append((rib["foot_reach"], rib["foot_top"]))
            for reach, top in levels:
                u0, u1 = rib["at"] - rib["width"] / 2, rib["at"] + rib["width"] / 2
                v0, v1 = sorted((sign * (half - reach), sign * (half + 5)))
                out.append(Obstacle((u0, v0, u1, v1) if horizontal else (v0, u0, v1, u1), top, rib["kind"]))
        for b in self.blocks:
            w, d, t = b["w"] / 2, b["d"] / 2, b.get("taper", 0)
            # A gusset slopes down from the wall behind it. A strip is narrower at its top, on both sides.
            taper = ((0, t, 0, 0) if b["y"] > 0 else (0, 0, 0, t)) if b["kind"] == "gusset" else (t, 0, t, 0) if w < d else (0, t, 0, t)
            out.append(Obstacle((b["x"] - w, b["y"] - d, b["x"] + w, b["y"] + d), b["top"], b["kind"], taper))
        return out

    def section(self, z, inset=0.0):
        """What an insert may occupy at height z, `inset` away from everything.

        An insert is lowered in from above, so its material at height z passes every height above z on the way down. A
        holder that ends at `top` therefore blocks all heights below it. The walls only open upwards and need no such care.
        """
        free = self.outline(z, inset).difference(unary_union([o.shape(inset, z) for o in self.obstacles() if z < o.top + inset]))
        return free.intersection(box(-self.width, -self.depth, 0, self.depth)) if self.half else free


_library = json.loads((Path(__file__).parent / "bins.json").read_text())
BINS = {}  # the entries of the file: names, evidence and dimensions. One that is "of" another differs from it only in what it states
for _b in _library["bins"]:
    _of = BINS.get(_b.get("of"), {"tub": {}})
    BINS[_b["id"]] = {**_of, **_b, "tub": {**_of["tub"], **_b.get("tub", {})}}
SOURCES = _library["sources"]


def container(id, corrections=None):
    """The inside of a container of the library, with the sizes that a person corrected."""
    return Container(**{**BINS[id]["tub"], **(corrections or {})})


CONTAINERS = {id: container(id) for id in BINS}
