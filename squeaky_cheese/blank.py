"""The blank: the block that an insert, or one part of it, is cut from, and where pockets may be cut into it.

The floor of a pocket has to clear everything below it: the bevel of the bin and the hollows for the holders and for raised
parts of the floor. So every place has a lowest level for a pocket floor, and the places for a floor at height z form a
Region. At any height a Region is a convex outline without some upright boxes, which makes it quick to find free stretches.
"""
import itertools
import math
from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from .bins import Container
from .limits import BRIM, BRIM_GAP, GRAIN, HANG, LARGE, LIP, POST, ROUND, TONGUE, WALL

ARC = 8          # segments in a quarter circle, within 0.04 mm of a true arc at the largest radius here
FAR = 9999.0     # beyond every container
SLOPE = 2 ** 0.5  # a 45 degree roof is `wall` thick where the pocket floor is this many times `wall` above it


def pieces(shape):
    """The polygons of a shape that may be empty, one polygon or several."""
    return [g for g in getattr(shape, "geoms", [shape]) if g.area > 0]


def gaps(low, high, taken):
    """The stretches from low to high that the intervals in `taken` leave free."""
    out = []
    for a, b in sorted(taken):
        if a > low:
            out.append((low, min(a, high)))
        low = max(low, b)
        if low >= high:
            return out
    return out + [(low, high)]


def rounded(shape, radius):
    """The shape with its convex corners rounded."""
    return shape.buffer(-radius, join_style="mitre").buffer(radius, quad_segs=ARC)


@dataclass(frozen=True)
class Hollow:
    """Room in the underside of a blank for one obstacle: a box up to `top`, closed by a 45 degree roof.

    A flat ceiling would need support, so the sides marked in `slopes` lean in from `top` upwards. They meet `rise` higher, or
    end there at the wall of the container or at a higher hollow. An obstacle that is narrower at its top gets a lower roof. A dome
    or pad gets a flat ceiling, which keeps the hollow low and prints as a bridge. Over a dome all four sides lean in to shorten it.
    """
    bounds: tuple
    top: float
    kind: str
    side: str | None       # the wall that the obstacle stands on, None for the floor
    slopes: tuple          # direction in which each of the bounds moves
    rise: float
    loose: float           # the room around the obstacle where that is more than the gap, because its position is less certain, or 0

    @property
    def apex(self):
        return self.top + self.rise

    @property
    def flat(self):
        """Whether it has a flat ceiling, which covers a dome or pad."""
        return self.kind in ("dome", "pad")

    def over(self, wall):
        """The lowest floor of a pocket that leaves `wall` everywhere above the hollow."""
        return self.apex + (1 if self.flat else SLOPE) * wall

    def ridge(self):
        """Where the roof closes, as bounds."""
        return tuple(v + s * self.rise for v, s in zip(self.bounds, self.slopes))

    def blocks(self, z, wall):
        """The box that a pocket with its floor at z must stay out of to leave `wall` everywhere, or None."""
        if z >= self.over(wall):
            return None
        inset = max(-wall, z - self.top - SLOPE * wall)
        grown = (v - o * wall for v, o in zip(self.bounds, (1, 1, -1, -1)))
        return tuple(b + s * inset if s else g for b, s, g in zip(self.bounds, self.slopes, grown))


class Region:
    """Where pockets may be at one level: a convex outline without some upright boxes. `seams` are the bounds of the part that
    it belongs to, far away on a side without a seam."""

    def __init__(self, hull, boxes=(), seams=(-FAR, -FAR, FAR, FAR)):
        self.seams = seams
        self.hull = hull
        self.boxes = [b for b in boxes if hull.intersects(box(*b))]

    @cached_property
    def shape(self):
        shape = self.hull.difference(unary_union([box(*b) for b in self.boxes])) if self.boxes else self.hull
        shapely.prepare(shape)
        return shape

    def holds(self, pocket):
        """Whether a pocket lies inside. For one pocket, this is much faster than `shape`."""
        a, b, c, d = pocket.bounds
        return self.hull.contains(pocket) and not any(
            x0 < c and a < x1 and y0 < d and b < y1 and pocket.relate_pattern(box(x0, y0, x1, y1), "T********") for x0, y0, x1, y1 in self.boxes)

    @property
    def bounds(self):
        return self.hull.bounds if not self.hull.is_empty else (0.0, 0.0, 0.0, 0.0)

    def clip(self, low, high, left=-FAR, right=FAR):
        """The part between two values of y, and of x."""
        return Region(self.hull.intersection(box(left, low, right, high)), self.boxes, self.seams)

    def inside(self, x, y):
        """The part at least x and y away from the seams at its sides and at its front and back."""
        a, b, c, d = self.seams
        return self.clip(b + y, d - y, a + x, c - x)

    def spans(self, y0, y1):
        """The stretches of x that are free over the full height from y0 to y1."""
        _, low, _, high = self.bounds
        if self.hull.is_empty or y0 < low - 1e-6 or y1 > high + 1e-6:
            return []
        # The outline is convex, so it is narrowest at one end of the band.
        ends = [self.hull.intersection(LineString([(-FAR, y), (FAR, y)])).bounds for y in (max(y0, low), min(y1, high))]
        a, b = max(e[0] for e in ends), min(e[2] for e in ends)
        return gaps(a, b, [(x0, x1) for x0, v0, x1, v1 in self.boxes if v0 < y1 and v1 > y0]) if a < b else []

@dataclass(frozen=True, eq=False)
class Blank:
    """The block for one insert, or one part of it, without its height."""
    container: Container
    gap: float      # to the container, on every side
    nozzle: float   # diameter of the nozzle that will print it
    cell: tuple | None = None  # bounds of the area of this part, for an insert in several parts
    name: str = ""  # of the part, such as "front left"
    posts: bool = False  # posts in the corners carry an upper tier, or stand below this one
    seat: float | None = None  # height at which an upper tier stands on this one, on its posts or on its top

    # --- sizes that follow from the nozzle ---

    @property
    def wall(self):
        """The wall that prints solid and stiff: four passes of the nozzle side by side, two for each of its faces. Pockets
        may leave as little as WALL where room is short."""
        return max(WALL, 4 * self.nozzle)

    @property
    def bevel(self):
        """The 45 degree bevel on upper edges. A wall, bevelled on both sides, keeps a top two passes wide."""
        return (self.wall - 2 * self.nozzle) / 2

    @property
    def foot(self):
        """Height of the upright foot, two layers, and size of the bevel above it, about as far as the first layer is squeezed outwards."""
        return self.nozzle

    # --- the outside ---

    @cached_property
    def shell(self):
        """The container as the insert follows it. Its bevel moves a corner face in by sqrt 2 times as much as a wall, so 45
        degrees at the corners needs that much height."""
        c = self.container
        return replace(c, bevel_rise=max(c.bevel_rise, SLOPE * c.bevel_run))

    def sharp(self, z, inset=0.0):
        """The outside at height z before its corners are rounded, `inset` away from the container."""
        shape = self.shell.outline(z, inset)
        if self.cell:
            x0, y0, x1, y1 = self.cell
            shape = shape.intersection(box(x0 + inset, y0 + inset, x1 - inset, y1 - inset))
        return shape

    def outline(self, z, inset=0.0):
        return rounded(self.sharp(z, inset), ROUND)

    @property
    def seams(self):
        """The seams around this part as bounds, far away where there is none."""
        if not self.cell:
            return -FAR, -FAR, FAR, FAR
        return tuple(v + side * self.gap / 2 for v, side in zip(self.cell, (1, 1, -1, -1)))

    @cached_property
    def frame(self):
        """Centre and half sizes (cx, cy, w, d) of the area that this blank fills."""
        x0, y0, x1, y1 = self.sharp(self.container.height).bounds
        return (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2

    # --- the underside ---

    @cached_property
    def hollows(self):
        c, kept, out = self.container, [], []
        for o in c.obstacles():
            # The position of a holder is less certain than that of a wall. In a container that was tried, the floor strips get
            # the gap alone, so that they stop the insert from sliding. Domes and pads are entered with room for their error.
            spare = 0.0 if c.gap is not None and o.kind in ("ridge", "dome", "pad") else min(2 * (2.0 if c.gap is None else c.gap), 2.0)
            x0, y0, x1, y1 = o.shape(self.gap).buffer(spare, join_style="mitre").bounds
            beyond = {"left": x0 < -c.width / 2, "right": x1 > c.width / 2, "front": y0 < -c.depth / 2, "back": y1 > c.depth / 2}
            sides = [side for side, past in beyond.items() if past]  # a ridge across the floor touches two walls and stands on neither
            kept.append(((x0, y0, x1, y1), sides[0] if len(sides) == 1 else None, o.top, o.kind, spare and self.gap + spare, o.taper))
        kept = _joined(kept)
        for b, side, top, kind, loose, taper in kept:
            if self.cell and not box(*b).intersects(box(*self.cell)):
                continue
            if kind == "dome":  # it is narrower at its top than at the floor, so the sides may lean in from HANG below its top
                low = max(top - HANG, 0.0)
                out.append(Hollow(b, low, kind, side, (1, 1, -1, -1), top + HANG - low, loose))
            elif kind == "pad":  # so wide that leaning sides would hardly shorten the bridge
                out.append(Hollow(b, top + HANG, kind, side, (0, 0, 0, 0), 0.0, loose))
            else:
                ways = []
                for slopes, rise in self._roofs(b, side, top, kept):
                    # The slope passes the obstacle's upper edge at the gap, and starts above the bevel at the lower edge of the hollow
                    low = max(top + self.gap - min(t for t, s in zip(taper, slopes) if s), self.gap, 2 * self.foot)
                    ways.append((b, low, kind, side, slopes, rise, loose))
                out.append(Hollow(*min(ways, key=lambda way: way[1] + way[5])))
        return out

    def _roofs(self, b, side, top, kept):
        """The ways to close a hollow, as the sides that lean in and how high they climb: as a gable across it, or, for one on a
        wall, from its front up to that wall, or to a higher hollow that is as wide, such as the one for the fins above a foot."""
        yield (0, 1, 0, -1), (b[3] - b[1]) / 2
        yield (1, 0, -1, 0), (b[2] - b[0]) / 2
        if side:
            front = {"right": 0, "back": 1, "left": 2, "front": 3}[side]
            k = 1 - front % 2  # the direction along the wall
            ends = [(self.container.width, self.container.depth)[front % 2] / 2]
            ends += [abs(a[front]) for a, wall, high, *_ in kept if wall == side and high > top and a[k] <= b[k] and a[k + 2] >= b[k + 2]]
            yield tuple((1, 1, -1, -1)[n] if n == front else 0 for n in range(4)), max(min(ends) - abs(b[front]), 0.0)

    def is_open(self, hollow, height):
        """Whether a hollow goes through to the top of an insert of this height, because its roof would leave less than a wall there."""
        return hollow.apex + self.wall > height

    @cached_property
    def closed(self):
        """The least height that closes above the strips on the floor. A lower insert is cut through by their grooves."""
        return max((h.apex + self.wall for h in self.hollows if h.kind == "ridge"), default=0.0)

    @cached_property
    def level(self):
        """The least height at which the insert is flat at the front and back for labels: closed above the feet of the holders there."""
        lid = self.container.insert_height
        return max((h.apex + self.wall for h in self.hollows if h.side in ("front", "back") and h.apex < lid - self.wall), default=0.0)

    def least(self, labels):
        """The least height of an insert that is in one piece and thick enough to lift, and flat for labels if it has them."""
        return max(LIP, self.closed, self.level if labels else 0)

    # --- where pockets may be ---

    def region(self, z, wall=WALL, height=math.inf):
        """Where a pocket with its floor at z may be, with `wall` left around it, in an insert of this height."""
        boxes = (h.blocks(-math.inf if self.is_open(h, height) else z, wall) for h in self.hollows)
        return Region(self.hull(z, wall), [b for b in boxes if b], self.seams)

    def hull(self, z, wall=WALL):
        """The outline of region()."""
        if (z, wall) not in self._hulls:
            shape = self.outline(z, self.gap + wall)
            self._hulls[z, wall] = self.between_posts(shape, wall) if self.seat is not None and self.posts else shape
            shapely.prepare(self._hulls[z, wall])
        return self._hulls[z, wall]

    @cached_property
    def _hulls(self):
        return {}

    def floor(self, shape):
        """The lowest floor for a pocket of this shape, or None where it cannot be at any height, and the height of insert
        that closes above every hollow below the pocket."""
        def clear(z):
            if z not in self._usable:
                # Rounding moves a pocket by up to GRAIN / 2, so a little more is allowed here. check() allows GRAIN.
                self._usable[z] = self.region(z, WALL - 0.6 * GRAIN)
            return self._usable[z].holds(shape)
        lid = self.container.insert_height
        closed = max((top for around, top in self._closing if around.intersects(shape)), default=0.0)
        if closed > lid or not clear(lid):
            return None, 0.0
        low = high = WALL
        if not clear(low):
            high = lid
        while high - low > GRAIN / 4:  # what fits at one height fits at every height above it
            middle = (low + high) / 2
            low, high = (low, middle) if clear(middle) else (middle, high)
        return round(high, 2), closed

    @cached_property
    def _usable(self):
        return {}

    @cached_property
    def _closing(self):
        """For each hollow, where it lies under a pocket, and the height of insert that closes above it."""
        return [(box(*h.blocks(0, WALL - GRAIN)), h.apex + self.wall) for h in self.hollows]

    # --- posts between two tiers ---

    @cached_property
    def corner_reach(self):
        """How far the insert reaches from its centre towards each corner of the bin, just above the bin's bevel."""
        turned = affinity.rotate(self.outline(self.shell.bevel_rise, self.gap), 45, origin=(0, 0))
        return turned.bounds[2]

    def between_posts(self, shape, more):
        """The part of a shape that is `more` away from the posts, whose inner faces cut across the corners."""
        far = self.corner_reach - POST - more
        return shape.intersection(affinity.rotate(box(-far, -far, far, far), 45, origin=(0, 0)))

    @cached_property
    def post_outlines(self):
        shape = self.outline(self.shell.bevel_rise, self.gap)
        return pieces(shape.difference(self.between_posts(shape, 0.0))) if self.posts else []

    # --- parts for the print bed ---

    def parts(self, way):
        """The parts from left to right, front row first, for seams at these x and y positions."""
        xs, ys = ([-FAR, *cut, FAR] for cut in way)
        if len(xs) == len(ys) == 2:
            return [self]
        g = self.gap / 2  # the gap between two parts is `gap` wide. Every face is moved in by `gap`, so a cell reaches half of it past its seam
        rows, columns = _names(len(ys) - 1, "front", "back"), _names(len(xs) - 1, "left", "right")
        return [replace(self, cell=(x0 - g, y0 - g, x1 + g, y1 + g), name=" ".join(filter(None, (row, column))))
                for row, y0, y1 in zip(rows, ys, ys[1:]) for column, x0, x1 in zip(columns, xs, xs[1:])]

    def divisions(self, bed):
        """The ways to divide the insert into the fewest parts that all fit the print bed, as (x positions, y positions).

        The seams run between the separator holders on opposite walls. Each part is then notched around half a holder at its
        corners, and the holders keep it in place in the bin. A container without suitable holders is divided evenly, and its
        parts are held by the walls and by each other.
        """
        c = self.container
        if c.half or fits(bed, c.width, c.depth):  # half a bin is smaller than the bed of any printer here
            return [((), ())]
        room = min(bed[:2]) - 2 * (BRIM + BRIM_GAP)
        held, even = [], []
        for size, walls in ((c.width, ("front", "back")), (c.depth, ("left", "right"))):
            even.append([tuple(size * (k / n - 0.5) for k in range(1, n)) for n in range(1, math.ceil(size / room) + 1)])
            at = sorted({r["at"] for r in c.ribs if r["wall"] in walls and r["kind"] in ("pair", "ladder")})
            held.append([cut for n in range(len(at) + 1) for cut in itertools.combinations(at, n)] if at else even[-1])
        for ways in (held, [h + e for h, e in zip(held, even)]):
            options = [way for way in itertools.product(*ways) if all(fits(bed, w, d) for w, d in itertools.product(*self.sizes(way)))]
            if options:
                break
        count = lambda way: (len(way[0]) + 1) * (len(way[1]) + 1)
        fewest = min(map(count, options))
        return [way for way in options if count(way) == fewest]

    def sizes(self, way):
        """The widths of the columns and the depths of the rows of parts."""
        c = self.container
        return [np.diff([-size / 2, *cut, size / 2]) for size, cut in zip((c.width, c.depth), way)]


def blank_for(container, gap, nozzle):
    """The blank for a whole container, or for its left half as if the insert had two parts."""
    blank = Blank(container, gap, nozzle)
    return replace(blank.parts(((0,), ()))[0], name="") if container.half else blank


def fits(bed, width, depth):
    """Whether a part of this size fits the print bed with its brim: 0 if it does not, 1 as it is, 2 turned by 90 degrees."""
    x, y = bed[:2]
    room = 2 * (BRIM + BRIM_GAP)
    return 1 if width + room <= x and depth + room <= y else 2 if width + room <= y and depth + room <= x else 0


def usual_nozzle(container):
    """0.8 mm for drawers and other large containers, 0.6 mm for the rest."""
    return 0.8 if max(container.width, container.depth) > LARGE else 0.6


def usual_gap(container):
    """The gap to the walls on every side. A container that was tried with a printed part, or has the size of one that was, has
    its own. It covers the variation between prints, about 0.2 mm on each side, and the error of the size, which is larger for a drawer."""
    return 2.0 if container.gap is None else container.gap


def _joined(kept):
    """Hollows as (bounds, wall, top, kind, loose, taper). Two on one wall with less than a TONGUE between them become one, as high as
    the higher. Where one spans the other along the wall, such as the fin of a holder and its foot, both stay as they are."""
    out = []
    for b, side, top, kind, loose, taper in sorted(kept, key=lambda h: h[0]):
        k = 0 if side in ("front", "back") else 1  # the direction along the wall
        for n, (a, wall, high, name, spare, _) in enumerate(out):
            if side and wall == side and a[k] < b[k] < a[k + 2] + TONGUE and a[k + 2] < b[k + 2]:
                out[n] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])), side, max(top, high), name, max(loose, spare), (0, 0, 0, 0)
                break
        else:
            out.append((b, side, top, kind, loose, taper))
    return out


def _names(n, first, last):
    return {1: [""], 2: [first, last], 3: [first, "middle", last]}.get(n, [f"{first} {k + 1}" for k in range(n)])
