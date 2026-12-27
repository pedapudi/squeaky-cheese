"""Where the pockets go: the places that one pocket may take, layouts for all of them, and how many fit.

A layout is rows in rooms. A room is the Region of one part of the insert, or of several parts together where an object is longer than one.
"""
import functools
import itertools
from dataclasses import dataclass, replace

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import MultiPoint, Point, box
from shapely.ops import nearest_points, unary_union

from .bins import CONTAINERS
from .blank import FAR, Region, blank_for, usual_nozzle
from .insert import Insert, blank_of, fitted, form, label_strips, own_depth, settled, tiers
from .limits import GRAIN, GRIP, PINCH, REACH, WALL
from .project import Item

ACROSS = 6  # how far a pocket that crosses a seam reaches past it on both sides, so that its round ends leave no thin wedge beside the seam


# --- the places for one pocket --------------------------------------------------------------

def _sum(a, b):
    """The Minkowski sum of two polygons: everything that `a` covers when its origin moves over `b`."""
    if all(s.convex_hull.area < s.area * 1.001 for s in (a, b)):
        p, q = map(shapely.get_coordinates, (a, b))
        return MultiPoint((p[:, None] + q[None]).reshape(-1, 2)).convex_hull
    # The sum of two unions is the union of the sums of their parts, and for two triangles that is the hull of nine points
    p, q = (shapely.get_coordinates(shapely.constrained_delaunay_triangles(s.simplify(0.05))).reshape(-1, 4, 2)[:, :3] for s in (a, b))
    return unary_union(shapely.convex_hull(shapely.multipoints((p[:, None, :, None] + q[None, :, None]).reshape(-1, 9, 2))))


def _within(hull, shape):
    """Where the origin of a shape can be so that the shape lies inside a convex outline: where each of its corners does."""
    ring, corners = shapely.get_coordinates(hull.simplify(GRAIN / 2)), shapely.get_coordinates(shape.convex_hull.simplify(GRAIN / 2))
    return shapely.intersection_all(shapely.polygons(ring[None] - corners[:-1, None]))


def _turned(shape, angle):
    return affinity.rotate(shape, angle, origin=(0, 0))


def _clear(area, shape, boxes):
    """The part of an area where the origin of a shape can be so that the shape stays out of the boxes."""
    mirrored = _turned(shape, 180)
    return area.difference(unary_union([_sum(box(*b), mirrored) for b in boxes])) if boxes and not area.is_empty else area


def places(insert, item, angle, apart=WALL):
    """Everywhere that the centre of an item's pocket may be at an angle, with `apart` of wall to every other pocket.

    A pocket also keeps clear of the seams between parts, or crosses them by ACROSS on both sides. For a pocket of an odd shape
    that is not always enough, so whoever takes a place by itself also asks Insert.slivers, as check does.
    """
    region = insert.room(insert.level(item), WALL)
    shape = _turned(form(item).pocket, angle)
    area = _clear(_within(region.hull, shape), shape, region.boxes)
    mirrored, taken, zones = _turned(shape, 180), [], {}
    for other in insert.items:
        if other.id == item.id:
            continue
        key = form(other), other.angle
        if key not in zones:
            zones[key] = _sum(_turned(form(other).pocket, other.angle).buffer(apart), mirrored)
        taken.append(affinity.translate(zones[key], other.x, other.y))
    clear = WALL + insert.blank.gap / 2
    for k, cut in enumerate(insert.way):
        low, high = shape.bounds[k], shape.bounds[k + 2]
        for at in cut:
            first, last = at - clear - high, at + clear - low
            for a, b in ((first, at + ACROSS - high), (at - ACROSS - low, last)) if high - low > 2 * ACROSS else ((first, last),):
                taken.append(box(a, -FAR, b, FAR) if k == 0 else box(-FAR, a, FAR, b))
    return area.difference(unary_union(taken))


def nearest(area, x, y):
    """The point of an area closest to (x, y), rounded, or None if the area is empty."""
    if area.is_empty:
        return None
    p = nearest_points(area, Point(x, y))[0]
    return round(p.x, 2), round(p.y, 2)


def spot(shape, region):
    """Where a pocket fits in an empty region, as (angle, x, y), or None if it fits at no angle.

    Straight places are preferred, then the angle with the most room to spare. Angles are whole degrees.
    """
    x0, y0, x1, y1 = region.bounds
    for angles in ((0, 90, 180, 270), range(360)):
        found = []
        for angle in angles:
            turned = _turned(shape, angle)
            a, b, c, d = turned.bounds
            if c - a <= x1 - x0 and d - b <= y1 - y0 and not (area := _within(region.hull, turned)).is_empty:
                found.append((len(angles) > 4 and np.ptp(np.reshape(area.bounds, (2, 2)), axis=0).sum(), angle, turned, area))
        for _, angle, turned, area in sorted(found, key=lambda f: -f[0]):
            if not (area := _clear(area, turned, region.boxes)).is_empty:
                middle = area.centroid
                return float(angle), *(nearest(area, 0, 0) if area.distance(Point(0, 0)) < GRAIN else nearest(area, middle.x, middle.y))
    return None


def homes(item, gap):
    """Ids of the containers with a place for the object below the known lid height, those with the least space first."""
    out = []
    for id, c in CONTAINERS.items():
        blank, lid = blank_for(c, gap, usual_nozzle(c)), c.insert_height
        if lid - item.thickness >= WALL and spot(form(item).pocket, blank.region(lid - item.thickness, WALL, lid)):
            out.append((blank.region(lid - GRAIN, 0.0, lid).shape.area * lid, id))
    return [id for _, id in sorted(out, key=lambda o: o[0])]


# --- rows ---------------------------------------------------------------------------------

def _footprint(item, gap, space):
    """Length and width of a pocket, and the least distance to the next one along and across it. Fingers pinch its long sides."""
    length, width = item.size
    room = max(gap, space - 2 * item.clearance)
    grown = 2 * item.clearance
    return length + grown, width + grown, *((gap, room) if length >= width else (room, gap))


@dataclass
class Stretch:
    """A free stretch of a row in a grid, with places for `most` equal objects."""
    room: int
    row: int
    y: float
    middle: float
    most: int
    count: int = 0


class Grid:
    """Rows of equal pitch for equal objects that all lie the same way, in the middle of each room."""

    def __init__(self, rooms, footprint, angle):
        length, width, along, across = footprint
        self.angle = angle
        self.w, self.h, self.dx, self.dy = (length, width, along, across) if angle == 0 else (width, length, across, along)
        # Objects on both sides of a seam share the space between them.
        self.rooms = [self._options(n, room.inside(self.dx / 2, self.dy / 2)) for n, room in enumerate(rooms)]

    def _options(self, n, room):
        """The stretches with every number of rows, from one row upwards."""
        _, low, _, high = room.bounds
        out, step = [], self.h + self.dy
        for rows in range(1, int((high - low + self.dy + 1e-6) / step) + 1):
            found = []
            for r in range(rows):
                y = (low + high) / 2 + (r - (rows - 1) / 2) * step
                for a, b in room.spans(y - self.h / 2, y + self.h / 2):
                    if places := int((b - a + self.dx + 1e-6) / (self.w + self.dx)):
                        found.append(Stretch(n, r, y, (a + b) / 2, places))
            out.append((sum(s.most for s in found), rows, found))
        return out

    @property
    def most(self):
        return sum(max((o[0] for o in options), default=0) for options in self.rooms)

    def fill(self, count):
        """The stretches with `count` objects, in the fewest rows that hold each room's share of them, or None."""
        most = [max((o[0] for o in options), default=0) for options in self.rooms]
        if sum(most) < count:
            return None
        used, left = [], count
        for n, options in enumerate(self.rooms):
            share = min(most[n], max(round(left * most[n] / max(1, sum(most[n:]))), left - sum(most[n + 1:])))
            left -= share
            if not share:
                continue
            _, rows, found = next(o for o in options if o[0] >= share)
            for s in found:
                s.count = s.most
            for _ in range(sum(s.most for s in found) - share):  # places left over are at the ends of the outer rows, where the finger notches go
                max((s for s in found if s.count), key=lambda s: (abs(s.row - (rows - 1) / 2), s.count)).count -= 1
            used += [s for s in found if s.count]
        return used

    def lay(self, items):
        """The items in their places, or None if there are too few. Raised are those on the white squares of a chessboard."""
        used = self.fill(len(items))
        if used is None:
            return None
        laid, left = [], iter(items)
        for s in used:
            for c in range(s.count):
                x = s.middle + (c - (s.count - 1) / 2) * (self.w + self.dx)
                white = (s.row + min(c, s.count - 1 - c)) % 2 == 0  # both ends of a row alike
                laid.append(replace(next(left), x=round(x, 2), y=round(s.y, 2), angle=self.angle, raised=white, is_new=False))
        return laid


@dataclass
class Lying:
    """An object in one of the two directions: its size, and the distance that it needs to a neighbour on x and on y."""
    item: Item
    angle: float
    w: float
    h: float
    dx: float
    dy: float
    floor: float  # the highest one for its pocket


@dataclass
class Row:
    """Objects side by side, from y upwards."""
    y: float
    objects: list
    h = property(lambda self: max(o.h for o in self.objects))
    dy = property(lambda self: max(o.dy for o in self.objects))


class Shelves:
    """Rows of unlike objects in one room, from y = start upwards.

    `room` gives the Region for a floor at a height. A higher floor has more space, above the bin's bevel and the feet of the
    holders, but a tall object needs a low one. So each row has the floor of its tallest object. Rows lie where the holders
    leave room, which is not always one after another.
    """

    def __init__(self, room, start=None):
        self.room, self.rows = room, []
        _, self.low, _, self.high = room(FAR).bounds
        self.start = self.low if start is None else start

    def add(self, new):
        """Puts an object in the first row with a place for it. Says whether there was one."""
        for row in self.rows:
            if self._stretches(wider := Row(row.y, [*row.objects, new]), row):
                row.objects = wider.objects
                return True
        room = self.room(new.floor)
        ends = [row.y + row.h + max(row.dy, new.dy) for row in self.rows]
        for y in sorted(y for y in (self.start, room.bounds[1], *(b[3] for b in room.boxes), *ends) if y >= self.start):
            if self._stretches(row := Row(y, [new])):
                self.rows.append(row)
                return True
        return False

    @property
    def used(self):
        """How much of the hull is taken, from 0 to 1."""
        return sum(o.w * row.h for row in self.rows for o in row.objects) / max(self.room(FAR).hull.area, 1.0)

    def _stretches(self, row, old=None):
        """The objects of a row in its free stretches, as (low end, high end, objects), each in the emptiest. None if one of them finds
        no place, or if the row is too close to another one. `old` is the row that it replaces."""
        for other in self.rows:
            apart = max(row.dy, other.dy) - GRAIN
            if other is not old and row.y < other.y + other.h + apart and other.y < row.y + row.h + apart:
                return None
        stretches = [(a, b, []) for a, b in self.room(min(o.floor for o in row.objects)).spans(row.y, row.y + row.h)]
        for o in row.objects:
            left, best = max(((b - a - _length([*run, o]), n) for n, (a, b, run) in enumerate(stretches)), default=(-1, 0))
            if left < 0:
                return None
            stretches[best][2].append(o)
        return [s for s in stretches if s[2]]

    @property
    def middle(self):
        """Where the first row has to begin for the rows to lie in the middle of the room."""
        used = max(row.y + row.h for row in self.rows) - min(row.y for row in self.rows) if self.rows else 0
        return (self.low + self.high - used) / 2

    def laid(self):
        for row in self.rows:
            for a, b, run in self._stretches(row, row):
                start = (a + b - _length(run)) / 2
                for n, o in enumerate(run):
                    x = start + (_length(run[:n + 1]) - o.w / 2)
                    yield replace(o.item, x=round(x, 2), y=round(row.y + row.h / 2, 2), angle=o.angle, is_new=False)


def _length(objects):
    """How long a run of objects is. Of two neighbours, the one that needs more space sets the distance."""
    return sum(o.w for o in objects) + sum(max(a.dx, b.dx) for a, b in itertools.pairwise(objects))


def _shelve(rooms, items, gap, space, highest):
    """Unlike items in rows, the widest first, each in the emptiest room that has a place for it, or None if one finds no place.
    This spreads the items, so that every part keeps some free edge for its finger notches. highest(item) is the highest floor for it."""
    lying = []
    for item in items:
        length, width, along, across = _footprint(item, gap, space)
        lying.append((Lying(item, 0.0, length, width, along, across, highest(item)), Lying(item, 90.0, width, length, across, along, highest(item))))
    lying.sort(key=lambda ways: (-ways[0].h, -ways[0].w))

    def pack(rooms, starts):
        shelves = [Shelves(room, start) for room, start in zip(rooms, starts)]
        for ways in lying:
            if not any(s.add(way) for s in sorted(shelves, key=lambda s: s.used) for way in ways):
                return None
        return shelves
    # The rows belong in the middle of their rooms, away from the corners. How many there are, and so where the first begins,
    # comes from a trial: from the front edge, or in the rectangle around the room if the corners there are in the way.
    front = pack(rooms, [None] * len(rooms))
    around = [lambda z, whole=Region(box(*room(FAR).bounds)): whole for room in rooms]
    for trial in (front, pack(around, [None] * len(rooms))):
        if found := trial and pack(rooms, [s.middle for s in trial]):
            break
    else:
        found = front
    return [i for s in found for i in s.laid()] if found else None


# --- layouts ------------------------------------------------------------------------------

def arranged(project):
    """The project with all items laid out as a starting point, and its heights and depths up to date.

    Equal objects get a grid, and others get rows. An object that fits nowhere straight goes where it fits, at an angle.
    """
    if not project.items:
        return settled(project)
    project = replace(project, items=tuple(replace(i, raised=False) for i in project.items))
    if not project.upper:
        return settled(project.with_items(_Search(blank_of(project), project, project.items, project.height, project.auto).best()))
    project = _shared(project)
    low = [i for i in project.items if not i.upper]
    if low:
        blank = replace(blank_of(project), posts=any(not i.finger for i in low), seat=0.0)
        project = project.with_items(_Search(blank, project, low, project.height, project.auto).best())
    project = settled(project)
    upper = tiers(project)[1]
    if upper.items:
        project = project.with_items(_Search(upper.blank, project, upper.items, upper.height, project.upper["auto"]).best())
    return settled(project)


def beside(project):
    """The project with a place for every new item, nearest the middle, while the others stay where they are. None if there
    are no others, or if a new item finds no place."""
    new, old = ([i for i in project.items if i.is_new is wanted] for wanted in (True, False))
    if not new or not old or project.choose or project.fill:
        return None
    project = settled(replace(project, items=tuple(old)))
    for item in new:
        open_to = [(t, replace(item, upper=t.name == "upper")) for t in tiers(project) if item.tier in (None, t.name or None)]
        found = next(filter(None, (_added(t, i, _floors(t, i)) for t, i in open_to)), None)
        if not found:
            return None
        project = settled(project.adding([found]))
    return project


def _between_labels(blank, label, height):
    """The values of y between the two label strips, far away without labels."""
    strips = label_strips(blank, label, height)
    return (strips[1][3] + blank.bevel, strips[0][1] - blank.bevel) if strips else (-FAR, FAR)


def _floors(insert, item):
    """The heights for the floor of a new pocket: what its object needs in this insert, or else as high as the lid allows."""
    low = max(WALL, insert.height - (own_depth(item) if item.auto else item.depth))
    follows = insert.project.upper["auto"] if insert.name == "upper" else insert.project.auto
    return sorted({low, max(low, insert.blank.container.insert_height - item.thickness)}) if follows else [low]


def _added(insert, item, floors, angles=(0.0, 90.0)):
    """The item in the free place nearest the middle of an insert, if possible with room for fingers and beside the label strips,
    or None. The first of the floors and angles that has one is used."""
    project, blank = insert.project, insert.blank
    roomy = max(blank.wall, (project.spacing or REACH) - 2 * item.clearance)
    for apart, (front, back) in ((roomy, _between_labels(blank, project.label, insert.height)), (WALL, (-FAR, FAR))):
        for z, angle in itertools.product(floors, angles):
            tried = replace(item, depth=insert.height - z, angle=angle, is_new=False)
            y0, y1 = _turned(form(item).pocket, angle).bounds[1::2]
            area = places(insert, tried, angle, apart).intersection(box(-FAR, min(front - y0, back - y1), FAR, back - y1))
            while spot := nearest(area, 0, 0):
                tried = replace(tried, x=spot[0], y=spot[1])
                if not Insert(blank, [tried], insert.height, project, way=insert.way).slivers:
                    return replace(tried, depth=item.depth)
                area = area.difference(Point(spot).buffer(ACROSS))
    return None


def _shared(project):
    """Divides the objects between two tiers by the area of their pockets, except those that a person gave a tier.

    The tallest go below. Each tier is as tall as its tallest object requires, so tall objects take the least height
    together, and the heavy ones are at the bottom.
    """
    area = lambda i: form(i).pocket.area
    half = sum(map(area, project.items)) / 2
    low = sum(area(i) for i in project.items if i.tier == "lower")
    out = []
    for i in sorted(project.items, key=lambda i: -i.thickness):
        upper = i.tier == "upper"
        if not i.tier:
            upper = low + area(i) / 2 > half
            low += area(i)  # also after the first one above, so that all the shorter ones follow it
        out.append(replace(i, upper=upper))
    return project.with_items(out)


@dataclass(frozen=True)
class Way:
    """One way to lay the items out: the rooms to fill, each as a function that gives its Region for a floor at a height, the
    thinnest wall, and for equal objects the angle that all of them have."""
    rooms: list
    wall: float
    angle: float | None


class _Search:
    """Finds a layout for the items of one insert or tier."""

    def __init__(self, blank, project, items, height, auto):
        self.blank, self.project, self.items, self.height, self.auto = blank, project, list(items), height, auto
        self.asked = project.spacing or 0
        self.way = Insert(blank, (), height, project).way  # the seams between parts
        self.equal = len({(i.outline, i.clearance, i.finger, i.thickness) for i in items}) == 1
        lid = blank.container.insert_height
        self.ceiling = lid if auto else height
        if auto:
            # The height follows from the layout. A floor lower than the least height allows gains nothing, and on the way
            # up to the lid, room is gained above the bin's bevel and above each hollow.
            high = self.highest(min(items, key=lambda i: i.thickness))
            low = min(high, max(WALL, blank.least(project.label) - max(map(own_depth, items))))
            steps = [blank.shell.bevel_rise, *(h.over(WALL) for h in blank.hollows)]
            self.levels = sorted({low, *(z for z in steps if low < z < high), high})
        else:
            self.levels = [FAR]
        # The label strips are kept free if possible
        self.between = list(dict.fromkeys((_between_labels(blank, project.label, blank.least(project.label) if auto else height), (-FAR, FAR))))

    def highest(self, item):
        """The highest floor for a pocket: with the object under the lid, or as deep as the pocket of a person's choice."""
        return max(WALL, self.ceiling - item.thickness) if self.auto else max(0.0, self.height - item.depth)

    def ways(self, between):
        """Groups of ways: with every item inside one part, or else in rows across the seams of one direction, or of both."""
        xs, ys = self.way
        cuts = [(xs, ys)] + [((), ys), (xs, ())] * bool(xs and ys) + [((), ())] * bool(xs or ys)
        walls = dict.fromkeys((self.blank.wall, WALL))
        for cut in cuts:
            blanks = self.blank.parts(cut)
            room = lambda b, level, wall: functools.cache(lambda z: b.region(min(z, level), wall, self.ceiling).clip(*between))
            yield [Way(rooms, wall, angle) for wall in walls for level in self.levels for rooms in [[room(b, level, wall) for b in blanks]]
                   for angle in ((0.0, 90.0) if self.equal else (None,))]

    def grid(self, way, space):
        item = self.items[0]
        return Grid([room(self.highest(item)) for room in way.rooms], _footprint(item, way.wall, space), way.angle)

    def lay(self, way, space):
        """The items with this much space beside each, or None if they do not fit. In a grid of objects that are pinched, every
        second one is raised."""
        if not self.equal:
            half = max(way.wall, space) / 2  # objects on both sides of a seam share the space between them
            return _shelve([functools.cache(lambda z, room=room: room(z).inside(half, half)) for room in way.rooms], self.items, way.wall, space, self.highest)
        laid = self.grid(way, space).lay(self.items)
        pinched = not self.items[0].finger and self.items[0].thickness >= 2 * PINCH
        if laid and not (pinched and len({i.y for i in laid}) > 1 and len({i.raised for i in laid}) > 1):  # else there is nothing to stand out from
            laid = [replace(i, raised=False) for i in laid]
        return laid

    def insert(self, items):
        height, items = fitted(self.blank, items, self.height, self.auto, self.project.label)
        return Insert(self.blank, items, height, self.project, way=self.way)

    def worth(self, insert):
        """What more space may not take away: room under the lid, notches for every part, and places for labels."""
        return -insert.over, sum(map(bool, insert.notches)), len(insert.labels)

    def best(self):
        if len(self.items) == 1:
            item, empty = self.items[0], Insert(self.blank, (), self.ceiling, self.project, way=self.way)
            floors = [min(z, self.highest(item)) for z in self.levels]
            slanted = spot(form(item).pocket, self.blank.region(self.highest(item), WALL, self.ceiling))
            if alone := _added(empty, item, floors) or slanted and _added(empty, item, floors, slanted[:1]):
                return [alone]
        # The space to start from: what is asked for, what is known to be enough for a finger, or what there is. An insert
        # that cannot be lifted out is worse than one with fewer labels, but not than one with too little space for a finger.
        fallback = None
        for between, start in itertools.product(self.between, sorted({self.asked, REACH, 0}, reverse=True)):
            if fallback and start < REACH:
                continue
            for group in self.ways(between):
                if laid := self.choice(group, start, bool(fallback)):
                    if fallback or not self.project.notches or all(self.insert(laid).notches):
                        return laid
                    fallback = fallback or laid
        return fallback or self.squeezed()

    def choice(self, group, start, lifted):
        """The layout with the most space beside the objects, up to GRIP, that keeps what is worth keeping, or None if no way
        holds all of them. Of layouts with nearly the most space, it is the one that makes the lowest insert.
        `lifted` asks for notches in every part."""
        most, found = max(GRIP, self.asked), []
        for way in group:
            def good(space, least=None):
                """The layout with this much space and what it is worth, or None if it is worth less than `least`."""
                laid = self.lay(way, space)
                insert = laid and self.insert(laid)
                if insert and not insert.slivers and (not lifted or all(insert.notches)):
                    worth = self.worth(insert)
                    return (worth, insert.height, laid) if not least or all(a >= b for a, b in zip(worth, least)) else None
            if first := good(start):
                space, best = _widest(functools.partial(good, least=first[0]), start, most, first)
                less = max(start, space - NEARLY)
                found += [(space, *best)] + [(less, *other) for other in [good(less, first[0])] if other]
        if not found:
            return None
        worth = max(worth for _, worth, _, _ in found)
        enough = max(space for space, w, _, _ in found if w == worth) - NEARLY
        laid = min((f for f in found if f[1] == worth and f[0] >= enough), key=lambda f: (f[2], -f[0]))[3]
        # Raised objects stand on higher floors, so in one of the two patterns more raised parts of the bin floor fit below them.
        other = [replace(i, raised=not i.raised) for i in laid] if any(i.raised for i in laid) else laid
        return min((laid, other), key=lambda laid: ((insert := self.insert(laid)).height, sum(i.depth for i in insert.items)))

    def squeezed(self):
        """The items in rows that run into the walls, for a person to see that they do not fit."""
        x0, _, x1, _ = self.blank.region(self.levels[-1], WALL, self.ceiling).bounds
        room = Region(box(-FAR, -FAR, FAR, FAR))
        half = max((x1 - x0) / 2, *(i.size[0] for i in self.items))
        return _shelve([lambda z: room.clip(-FAR, FAR, -half, half)], self.items, WALL, 0, self.highest)


NEARLY = 1.0  # a lower insert is worth this much of the space beside the objects


def _widest(good, low, high, laid):
    """The widest space from low to high for which good(space) gives a layout, and that layout. `laid` is the one for `low`."""
    if found := good(high):
        return high, found
    while high - low > 0.2:
        middle = (low + high) / 2
        if found := good(middle):
            low, laid = middle, found
        else:
            high = middle
    return low, laid


def capacity(project, item):
    """How many objects equal to this one an insert with nothing else holds, with room for a finger beside each."""
    search = _Search(blank_of(project), project, [item], project.height, project.auto)
    if item.thickness + WALL > (project.container.insert_height if project.auto else project.height + item.thickness - item.depth):
        return 0
    grids = [search.grid(way, search.asked or REACH) for group in search.ways(search.between[0]) for way in group]
    for grid in sorted(grids, key=lambda g: -g.most):
        if not grid.most or not search.insert(grid.lay([replace(item, id=f"i{n}") for n in range(grid.most)])).slivers:
            return grid.most
    return 0
