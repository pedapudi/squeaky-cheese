"""An insert: a blank with a pocket for each item, and everything that follows from where the items are.

An Insert is a value that never changes, so its pockets, parts, finger notches, label places and faults are worked out
once, when something asks for them. Its top is at z = height. A deep bin can hold two, one above the other; tiers() gives
one Insert for each.
"""
import functools
import itertools
import math
from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import MultiLineString, Polygon, box
from shapely.ops import unary_union

from .blank import ARC, FAR, blank_for, gaps, pieces, rounded
from .limits import FINGER, GRAIN, GRASP, GRIP, HAND, HEAD, HOOK, LIP, PINCH, REACH, SPAN, STEP, TONGUE, WALL


class Form:
    """The pocket of one kind of object, around the object's own origin.

    What is left of the insert in a gap of the outline, such as between the jaws of calipers, is held at one end only. Below
    TONGUE it would break, so the pocket takes the gap in. A "simple" pocket takes in every gap too narrow for a finger.
    """

    def __init__(self, outline, clearance, simple, chosen):
        pocket = Polygon(outline).buffer(clearance)
        self.convex = pocket.convex_hull.area < pocket.area * 1.001
        if not self.convex:
            r = (FINGER if simple else TONGUE) / 2
            closed = pocket.union(pocket.buffer(r).buffer(-r))  # the arcs of buffer() are chords, which would take a little off the clearance
            pocket = Polygon(closed.exterior)
        self.pocket, self.clearance, self.chosen = pocket, clearance, chosen
        self.outline = np.array(outline)

    @cached_property
    def grip(self):
        """Where along its length the object is grasped, and the extent of the pocket across it there.

        This is the place that a person chose, or else the place nearest its middle of area, where it balances, that is
        narrow enough for a hand."""
        x0, _, x1, _ = self.pocket.bounds

        def across(x):
            band = self.pocket.intersection(box(x - FINGER / 2, -FAR, x + FINGER / 2, FAR))
            return (band.bounds[1], band.bounds[3]) if band.area else (0.0, 0.0)
        if self.chosen is not None:
            x = min(max(self.chosen, x0), x1)
            return x, across(x)
        middle = round(self.pocket.centroid.x, 1) + 0.0
        steps = [middle + side * 5 * k for k in range(1, int((x1 - x0) / 5) + 1) for side in (-1, 1)]
        places = [middle] + [x for x in steps if x0 + FINGER / 2 <= x <= x1 - FINGER / 2]
        excess = lambda x: max(0.0, np.ptp(across(x)) - 2 * self.clearance - GRASP)
        x = min(places, key=lambda x: (round(excess(x)), abs(x - middle)))
        return x, across(x)

    @cached_property
    def slot(self):
        """A slot across the object where it is grasped, with room for a fingertip on both sides."""
        x, (low, high) = self.grip
        return box(x - FINGER / 2, low - FINGER / 2, x + FINGER / 2, high + FINGER / 2).buffer(-FINGER / 4).buffer(FINGER / 4)

    def pads(self, finger, least):
        """The places beside the object, `least` wide, where thumb and finger take hold of its long sides."""
        (x0, y0), (x1, y1) = self.outline.min(0), self.outline.max(0)
        x, y, far = (x0 + x1) / 2, (y0 + y1) / 2, max(least - self.clearance - 0.1, 0)
        if finger:
            x, (y0, y1) = self.grip
            y0, y1 = y0 + self.clearance, y1 - self.clearance
        if finger or x1 - x0 >= y1 - y0:
            return box(x - 1, y0 - far, x + 1, y1 + far)
        return box(x0 - far, y - 1, x1 + far, y + 1)


@functools.lru_cache(256)
def _form(outline, clearance, simple, grip):
    return Form(outline, clearance, simple, grip)


def form(item):
    """The Form of an item. Equal items share one."""
    return _form(item.outline, item.clearance, item.simple, item.grip)


def moved(shape, item):
    """A shape in the frame of an item, in bin coordinates."""
    a = math.radians(item.angle)
    c, s = math.cos(a), math.sin(a)
    return affinity.affine_transform(shape, (c, -s, s, c, item.x, item.y))


@dataclass(frozen=True)
class Notch:
    """A finger notch at the edge, from the top to the floor."""
    shape: Polygon
    undercut: Polygon | None  # where a fingertip hooks under the insert
    turn: float               # direction from the centre of the part to the notch, in degrees


class Insert:
    def __init__(self, blank, items, height, project, name="", way=None):
        """`way` has the seams between parts, as (x positions, y positions). Without it, the best one is chosen."""
        self.blank, self.items, self.height, self.project, self.name = blank, tuple(items), height, project, name
        if way is not None:
            self.way = way

    # --- pockets ---

    @cached_property
    def pockets(self):
        """The outline of each item's pocket in the bin."""
        return [moved(form(i).pocket, i) for i in self.items]

    @cached_property
    def _tree(self):
        return shapely.STRtree(self.pockets)

    def neighbours(self, distance):
        """For the index of each pocket, the pockets less than a distance away, as (index, distance)."""
        out = {}
        for a, b in self._tree.query(self.pockets, "dwithin", distance).T.tolist() if self.items else ():
            if a != b and (gap := self.pockets[a].distance(self.pockets[b])) < distance:
                out.setdefault(a, []).append((b, gap))
        return out

    def level(self, item):
        """Height of the pocket's floor."""
        return round(self.height - item.depth, 3)  # depths are rounded, and 33 - 29.51 is a little less than 3.49 to a computer

    def room(self, z, wall=WALL):
        """Where a pocket with its floor at z may be in this insert."""
        return self.blank.region(z, wall, self.height)

    @cached_property
    def slots(self):
        """What is cut beside the pocket of each item, or None: its finger slot, and the walls that its slot or pocket shares with
        the slot of another item, see _shared_walls(). A slot is only an aid, so it gives way to the outer wall and the hollows,
        and to the wall beside a seam unless the pocket crosses that seam too."""
        cells = [box(*b.cell) for b in self.parts if b.cell]

        def within(n, shape):
            pocket, room = self.pockets[n], self.room(self.level(self.items[n]))
            # Near the ridge of its roof, a hollow is narrow. What stands in the slot above it is as wide as a TONGUE.
            wide = [box(*b).union(box(*b).centroid.buffer(TONGUE / 2, cap_style="square")).envelope for b in room.boxes]
            area = room.hull.difference(unary_union(wide))
            if cells:
                near = [c for c in cells if c.intersects(pocket)]
                inside = near and near[0].contains(pocket)
                area = area.intersection(near[0].buffer(-self.blank.gap - WALL, join_style="mitre") if inside else unary_union(near))
            shape = shape.intersection(area).buffer(0)  # buffer(0) drops a slot without width
            return shape if shape.area else None
        out = [within(n, moved(form(i).slot, i)) if i.finger else None for n, i in enumerate(self.items)]
        for n, walls in _shared_walls(self.pockets, out, [self.level(i) for i in self.items]).items():
            out[n] = within(n, unary_union([out[n] or Polygon(), *walls]))
        return out

    @cached_property
    def cuts(self):
        """Every (shape, height of its floor) to remove from the top."""
        both = [(shape, self.level(i)) for i, *shapes in zip(self.items, self.pockets, self.slots) for shape in shapes]
        return [(shape, z) for shape, z in both if shape is not None]

    # --- parts ---

    @cached_property
    def way(self):
        """The seams, as (x positions, y positions). Among the divisions with the fewest parts, the best leaves no thin walls beside
        a seam, then crosses the fewest pockets, then has the most equal parts."""
        options = self.blank.divisions(self.project.bed)
        if len(options) == 1:
            return options[0]

        def cost(way):
            lines = _lines(way)
            thin = Insert(self.blank, self.items, self.height, self.project, way=way).slivers
            return len(thin), sum(p.intersects(lines) for p in self.pockets), round(sum(map(np.ptp, self.blank.sizes(way))))
        return min(options, key=cost)

    @cached_property
    def parts(self):
        return self.blank.parts(self.way)

    @cached_property
    def slivers(self):
        """Places where an item leaves a wall beside a seam too thin to print, as (item, outline of the place)."""
        lines, t, out = _lines(self.way), WALL, []
        if lines.is_empty:
            return out
        shapes = [(item, shape) for item, *both in zip(self.items, self.pockets, self.slots) for shape in both if shape is not None]
        for n in np.flatnonzero(shapely.dwithin([shape for _, shape in shapes], lines, t + self.blank.gap / 2)):
            item, shape = shapes[n]
            for part in self.parts:
                left = part.outline(self.height, self.blank.gap).difference(shape)
                # What a disc as wide as the thinnest wall cannot reach. In a corner that is the area left of the disc, which is
                # larger the sharper the corner is: t squared at about 21 degrees, where the point is thin over more than 5 mm.
                thin = left.difference(left.buffer(GRAIN - t / 2).buffer(t / 2))
                out += [(item, g) for g in pieces(thin) if g.area > t * t]
        return out

    # --- the top ---

    @cached_property
    def notches(self):
        """The finger notches of each part: two, or none where there is no room."""
        return [_notches(self, part) if self.project.notches else [] for part in self.parts]

    @cached_property
    def edge(self):
        """Size of the bevel on the upper edges, smaller if the pockets and slots leave walls thinner than the blank's usual one."""
        usual, cuts = self.blank.wall, np.array([*self.pockets, *pieces(unary_union([shape for shape, _ in self.cuts]))])  # slots join pockets
        apart = shapely.distance(*cuts[shapely.STRtree(cuts).query(cuts, "dwithin", usual)]) if len(cuts) else cuts
        beside = shapely.distance(cuts, self.room(self.height - GRAIN, 0.0).shape.boundary)
        thin = float(min([usual, *apart[apart > GRAIN], *beside]))
        return max(0.0, min(self.blank.bevel, (thin - 2 * self.blank.nozzle) / 2))

    @cached_property
    def labels(self):
        """Flat places for labels on the top, as bounds. Finger notches and pockets divide the two strips."""
        b, strips = self.blank.bevel, label_strips(self.blank, self.project.label, self.height)
        if not strips:
            return []
        top = self.room(self.height - GRAIN, b)
        cut = [s for s, _ in self.cuts] + [n.shape for pair in self.notches for n in pair] + (self.blank.post_outlines if self.blank.seat is not None else [])
        out = []
        for _, y0, _, y1 in strips:
            strip = box(-FAR, y0 - b, FAR, y1 + b)
            taken = [(s.bounds[0] - b, s.bounds[2] + b) for s in (c.intersection(strip) for c in cut if c.intersects(strip)) if s.area > 0]
            for low, high in top.spans(y0, y1):
                out += [(a, y0, e, y1) for a, e in gaps(low, high, taken) if e - a >= FINGER]
        return out

    # --- the outside of a stack ---

    @cached_property
    def reach(self):
        """Height of the highest object, or of the insert if nothing stands out."""
        return max([self.height, *(self.level(i) + i.thickness for i in self.items)])

    @property
    def over(self):
        """How far the insert or an object reaches past the highest point that the lid allows."""
        return max(0.0, round(self.reach - self.blank.container.insert_height, 2))

    def tight(self, least=REACH):
        """The items with less than `least` of clear space beside them where finger and thumb take hold, as (space, item).
        A finger slot does not add to it, because the next object may fill the slot."""
        items = [(n, i) for n, i in enumerate(self.items) if not i.assumed]
        if len(items) < 2:
            return []
        pads = [moved(form(i).pads(i.finger, least), i) for _, i in items]
        space = {}
        for k, other in self._tree.query(pads, "intersects").T:
            n, item = items[k]
            if other != n:
                space[n] = min(space.get(n, math.inf), self.pockets[n].distance(self.pockets[other]) + 2 * item.clearance)
        return [(space[n], self.items[n]) for n in sorted(space)]


def _lines(way):
    xs, ys = way
    return MultiLineString([((x, -FAR), (x, FAR)) for x in xs] + [((-FAR, y), (FAR, y)) for y in ys])


def _shared_walls(pockets, slots, floors):
    """The walls to take out because a finger slot leaves less than WALL to the pocket or slot of another item, as {index of
    the item: shapes}. A wall stands only above the higher floor of the openings beside it, so it is cut with the item that
    has this floor."""
    if not any(slots):
        return {}
    openings = [(n, shape) for shapes in (pockets, slots) for n, shape in enumerate(shapes) if shape is not None]
    shapes = [shape for _, shape in openings]
    near = zip(*shapely.STRtree(shapes).query(shapes, "dwithin", WALL))
    close = {k for pair in near if openings[pair[0]][0] != openings[pair[1]][0] and max(pair) >= len(pockets) for k in pair}
    out, gone, r = {}, Polygon(), WALL / 2 - GRAIN
    for z in sorted({floors[openings[k][0]] for k in close}):
        here = [k for k in close if floors[openings[k][0]] <= z]
        taken = unary_union([gone, *(shapes[k] for k in here)])
        # Where a disc as wide as WALL finds no place. Shapes that share no edges subtract many times faster, hence the GRAIN.
        for wall in pieces(taken.buffer(r, ARC).buffer(-r, ARC).difference(taken.buffer(GRAIN / 2, ARC))):
            beside = {openings[k][0] for k in here if shapes[k].distance(wall) < GRAIN} if wall.area > GRAIN else ()
            if len(beside) > 1:
                wall = wall.buffer(GRAIN, join_style="mitre")  # so that no film is left between the cuts
                out.setdefault(max(beside, key=lambda n: floors[n]), []).append(wall)
                gone = gone.union(wall)
    return out


def label_strips(blank, tall, height):
    """The two strips for labels along the front and the back, just inside the separator holders, as bounds."""
    if not tall:
        return []
    x0, y0, x1, y1 = between_holders(blank, height - GRAIN, 0.0, height)
    b = blank.bevel
    return [(x0 + b, y1 - b - tall, x1 - b, y1 - b), (x0 + b, y0 + b, x1 - b, y0 + b + tall)]


def between_holders(blank, z, wall, height):
    """The rectangle between the holders on opposite walls, for a floor at z, as bounds."""
    region = blank.region(z, wall, height)
    x0, y0, x1, y1 = region.bounds
    for h in blank.hollows:
        if h.side and (z < h.apex or blank.is_open(h, height)):
            a, b, c, d = h.bounds
            if h.side == "left": x0 = max(x0, c + wall)
            elif h.side == "right": x1 = min(x1, a - wall)
            elif h.side == "front": y0 = max(y0, d + wall)
            else: y1 = min(y1, b - wall)
    return x0, y0, x1, y1


# --- finger notches -----------------------------------------------------------------------

def _notches(insert, part):
    """Two notches at the edge to lift the insert or part by, mirror images through its centre so that it rises level.

    They take the room that the pockets and separator holders leave, on two opposite walls or corners. A notch beside a
    separator holder opens into the room for the holder, so that no thin wall stands between them. A strip on the floor runs
    on past the notch and keeps its distance. An undercut comes before width, and both give way when room is short.
    """
    cx, cy, w, d = part.frame
    solids = [(box(*h.bounds), 0.0, h.side is not None) for h in part.hollows] + [(p, 0.0, False) for p in part.post_outlines] + [(s, z, False) for s, z in insert.cuts]
    shapes, floors, holders = (np.array(column) for column in zip(*solids)) if solids else (np.array([]),) * 3

    @functools.cache
    def seen(turn):
        """The solids from the centre of the part, turned so that this direction is x."""
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        return shapely.transform(shapes, lambda p: (p - (cx, cy)) @ np.array([[c, -s], [s, c]]))

    hooks = (HOOK, 0) if insert.height - LIP - HOOK >= GRIP else (0,)
    sizes = (FINGER,) if 2 * min(w, d) <= SPAN else (HAND, FINGER)
    for hook, size in itertools.product(hooks, sizes):
        # What stands lower than the undercut matters only as far as the notch itself reaches
        reach = np.where(floors < insert.height - LIP + TONGUE, hook, 0) + TONGUE if solids else shapes
        if found := _best_pair(part, seen, reach, holders, size / 2):
            angle, far, low, high = found
            break
    else:
        return []

    def notch(turn, deeper):
        """The room of a notch. On a corner it widens outwards, so that its sides meet the walls squarely."""
        ends = [(x, (x - (far - GRIP)) * (angle % 90 > 0)) for x in (far - GRIP - deeper, far + 9)]
        shape = Polygon([(x, low - wider) for x, wider in ends] + [(x, high + wider) for x, wider in ends[::-1]])
        # The same radius as in the room for the holders. With a larger one, that room would cut a step into the round corner.
        shape = affinity.rotate(rounded(shape, part.wall), turn, origin=(0, 0))
        return affinity.translate(shape, cx, cy).intersection(box(*(part.cell or (-FAR, -FAR, FAR, FAR))))
    return [Notch(notch(turn, 0), notch(turn, hook) if hook else None, turn) for turn in (angle, angle + 180)]


def _best_pair(part, seen, reach, holders, half):
    """The place for a pair of notches as (direction, distance of the face from the centre, low and high end along the face), or
    None. The best is the one that fingers can press squarely, then the closest together."""
    corner, (_, _, w, d) = part.container.corner, part.frame
    # (direction, distance from the centre, offset of the face's middle, room to slide along the face)
    faces = [(0, w, 0, d - corner - half), (90, d, 0, w - corner - half)]
    if not part.cell and not part.posts and half - corner / 2 ** 0.5 <= 2:  # a notch much wider than the corner's face would cut the corner off
        faces += [(45, (w + d - corner) / 2 ** 0.5, (d - w) / 2 ** 0.5, 0), (135, (w + d - corner) / 2 ** 0.5, (w - d) / 2 ** 0.5, 0)]
    found = []
    for angle, far, middle, slide in faces:
        depth, slant = far - GRIP, angle % 90 > 0
        stretch = 2 ** 0.5 if slant else 1  # along the face, from a side of the notch
        # What stands between a notch and a holder is held at one end only. It is at least as wide as it is long, so it is never thin.
        beyond, apart = GRIP * stretch, TONGUE * stretch
        beside, others = [], []  # stretches of the face with a holder no deeper than the notch, and with anything else and its distance
        for turn in (angle, angle + 180) if len(reach) else ():
            close = shapely.bounds(seen(turn))[:, 2] > depth - reach
            near = shapely.intersection(seen(turn)[close], shapely.box(depth - reach[close], -FAR, far, FAR))
            for shape, holder in zip(near, holders[close]):
                if shape.area > 0:
                    x, y = shapely.get_coordinates(shape).T
                    y = y - np.sign(y) * (x - depth) * slant  # as seen along the sides of the notch
                    if holder and x.min() >= depth:
                        beside.append((y.min(), y.max()))
                    else:
                        others.append((y.min(), y.max(), beyond if holder else apart))
        beside = [(g.bounds[0], g.bounds[2]) for g in pieces(unary_union([box(a, 0, b, 1) for a, b in beside]))]

        def free(low, high, but=None):
            taken = others + [(a, b, beyond) for a, b in beside if (a, b) != but]
            return gaps(low, high, [(a - by, b + by) for a, b, by in taken])
        spots = [(v := min(max(middle, a + half), b - half), v - half, v + half)
                 for a, b in free(middle - slide - half, middle + slide + half) if b - a > 2 * half - GRAIN]
        for a, b in beside:  # the notch goes up to the holder and takes in the room for it
            spots += [(v, low, high) for v, low, high in ((a - half, a - 2 * half, b), (b + half, a, b + 2 * half))
                      if abs(v - middle) <= slide and free(low, high, (a, b)) == [(low, high)]]
        if spots:
            v, low, high = min(spots, key=lambda s: abs(s[0] - middle))
            found.append((round(abs(math.atan2(v, far)), 2), far, angle, low, high))
    if not found:
        return None
    _, far, angle, low, high = min(found)
    return angle, far, low, high


# --- heights and depths -------------------------------------------------------------------

def own_depth(item):
    """How deep an object sits: flush if it has a finger slot, and otherwise with PINCH standing out. At least half of it is
    in the pocket, so that its middle is not above the edge and it does not tip over. A raised object among others stands
    STEP higher, with at least a third in the pocket."""
    h = item.thickness
    deep = h if item.finger else max(h - PINCH, h / 2)
    return max(deep - STEP, h / 3) if item.raised else deep


def fitted(blank, items, height, auto, label=0):
    """The height of an insert and its items, with the height and the depths that follow from the objects where "auto" says so.

    The insert is as tall as the deepest pocket with the floor below it. The floor is the lowest level where the pocket
    clears everything below it at its place. An object reaches no higher than the lid allows: if it would, its pocket is
    deeper. With labels, the insert is also tall enough to be flat there.
    """
    if not items or not (auto or any(i.auto for i in items)):
        return height, items
    lid = blank.container.insert_height
    floors, closes = zip(*(blank.floor(moved(form(i).pocket, i)) for i in items))
    floors = [z or WALL for z in floors]  # a pocket that fits nowhere is a fault, which issues() reports
    if auto:
        need = max(z + (own_depth(i) if i.auto else i.depth) for i, z in zip(items, floors))
        need = max(need, blank.least(label), *closes)
        height = min(math.ceil(10 * need - 1e-6) / 10, round(lid, 2))

    def deep(item, z):
        under_lid = height + item.thickness - lid
        return max(math.floor(100 * min(max(own_depth(item), under_lid), height - z) + 1e-6) / 100, 1)
    return height, tuple(replace(i, depth=deep(i, z)) if i.auto else i for i, z in zip(items, floors))


# --- tiers --------------------------------------------------------------------------------

def blank_of(project):
    return blank_for(project.container, project.fit, project.nozzle)


def lower_tier(project, height, items):
    """The lower one of two tiers. The upper one stands on it, or on posts in its corners if objects stand out.

    The posts are in the corners because the clipped corners hold few pockets, and the edges stay open for fingers and labels.
    """
    blank = blank_of(project)
    top = Insert(blank, items, height, project).reach
    posts = top > height + GRAIN
    return Insert(replace(blank, posts=posts, seat=top + HEAD if posts else height), items, height, project, "lower")


def upper_blank(lower):
    """The blank of the tier that stands on this one."""
    return replace(lower.blank, container=lower.blank.container.above(lower.blank.seat), seat=None)


@functools.lru_cache(8)
def tiers(project):
    """The inserts of a project, the lower one first. An insert that stands alone is named ""."""
    if not project.upper:
        return [Insert(blank_of(project), project.items, project.height, project)]
    lower = lower_tier(project, project.height, [i for i in project.items if not i.upper])
    return [lower, Insert(upper_blank(lower), [i for i in project.items if i.upper], project.upper["height"], project, "upper")]


def settled(project):
    """The project with its automatic heights and depths up to date."""
    if not project.upper:
        height, items = fitted(blank_of(project), project.items, project.height, project.auto, project.label)
        return replace(project, height=height, items=tuple(items))
    height, items = fitted(blank_of(project), [i for i in project.items if not i.upper], project.height, project.auto, project.label)
    project = replace(project.with_items(items), height=height)
    lower, upper = tiers(project)  # the height of the lower tier decides where the upper one stands
    height, items = fitted(upper.blank, upper.items, upper.height, project.upper["auto"], project.label)
    return replace(project.with_items(items), upper={**project.upper, "height": height})
