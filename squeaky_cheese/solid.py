"""The solids to print: an insert, its brim and support, and the fit gauge.

An insert prints standing on its floor: every face that looks down slopes at 45 degrees or steeper, and starts from solid
material. The only ceiling too wide for a bridge has a support of its own, which is pulled out from below.
"""
import math
from dataclasses import replace

import numpy as np
import shapely
import trimesh
from manifold3d import CrossSection, Manifold, OpType
from shapely import affinity
from shapely.geometry import Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

from .blank import ARC, FAR, pieces
from .insert import form
from .limits import BRIDGE, BRIM, BRIM_GAP, FIRST_LINE, GAUGE, GRAIN, HOOK, LARGE, LAYER, LIP, STRAND, TONGUE

PAST = 0.05  # how far a cut goes past the face that it meets, so that no skin is left on it


# --- pieces -------------------------------------------------------------------------------

def prism(shape, z0, z1):
    """A shape without holes between two heights."""
    rings = [np.asarray(orient(g).exterior.coords)[:-1] for g in pieces(shape)]  # Manifold fills anticlockwise contours only
    return CrossSection(rings).extrude(z1 - z0).translate((0, 0, z0)) if rings else Manifold()


def hull(*levels):
    """The convex solid between convex outlines, or lines, given as (shape, height)."""
    points = lambda s: s.exterior.coords if s.geom_type == "Polygon" else s.coords
    return Manifold.hull_points(np.array([(x, y, z) for s, z in levels for x, y in points(s)], float))


def flare(shape, z, r):
    """Room for a bevel around an opening: `shape` at height z, widening at 45 degrees until it is r wider."""
    out = [prism(shape, z, z + r)]
    disc = r * np.array([(math.cos(a), math.sin(a)) for a in np.arange(0, 2 * math.pi, math.pi / 8)])
    for g in pieces(shape):
        # Half a tenth of a millimetre is less than a printer resolves, and traced outlines have many more points than that.
        ring = np.asarray(g.simplify(0.05).exterior.coords)
        convex = g.convex_hull.area < g.area * 1.001
        for run in [ring[:-1]] if convex else [ring[k:k + 2] for k in range(len(ring) - 1)]:
            wide = (run[:, None] + disc).reshape(-1, 2)
            out.append(Manifold.hull_points(np.vstack([np.c_[run, np.full(len(run), z)], np.c_[wide, np.full(len(wide), z + r)]])))
    return union(out)


def union(solids):
    solids = list(solids)
    return Manifold.batch_boolean(solids, OpType.Add) if solids else Manifold()


def section(solid, z):
    """The outlines of a solid at one height, without its holes."""
    return pieces(unary_union([Polygon(ring).buffer(0) for ring in solid.slice(z).to_polygons() if len(ring) > 2]))


def to_trimesh(solid):
    """The surface of a solid as triangles. Those that lie in one plane within a thousandth of a millimetre are merged."""
    m = solid.as_original().simplify(1e-3).to_mesh()
    return trimesh.Trimesh(np.asarray(m.vert_properties)[:, :3], np.asarray(m.tri_verts), process=False)


# --- the block ----------------------------------------------------------------------------

class Block:
    """The solid that fills the space of a blank up to a height, without pockets.

    The upper edges are bevelled for the hand. The lower edges are bevelled so that a squeezed first layer stays inside the
    outline, and so that the hollows guide the insert onto the separator holders.

    The lower bevels, and the bin's own, start above an upright foot two layers high. If the second layer reached past the
    first, it would be printed on top of the brim and fuse to it. The foot also keeps what is left of the brim inside the outline.
    """

    def __init__(self, blank, height, edge=0.0, foot=0.0):
        """`edge` is the size of the upper bevels and `foot` that of the lower ones and the height of the upright foot."""
        self.blank, self.height, self.top, self.foot = blank, height, min(edge, height / 4), foot
        shell = blank.shell
        self.rise = shell.bevel_rise + foot  # the bin's bevel ends here
        slope = 2 ** 0.5 * shell.bevel_run / shell.bevel_rise if shell.bevel_rise else 0.0  # with the lower bevel it must not pass 45 degrees
        # At the heights between which each is straight: how far the bevels widen the openings, and how far they move the outside in
        self.bevels = {0.0: foot, foot: foot, 2 * foot: 0.0, height - self.top: 0.0, height: self.top}
        self.levels = {min(self.rise, height): 0.0, height - self.top: 0.0, 2 * foot: 0.0, foot: foot * max(0.0, 1 - slope), height: self.top}

    def outside(self, z):
        """The outline at one of the levels, or between two of them."""
        heights = sorted(self.levels)
        less = float(np.interp(z, heights, [self.levels[h] for h in heights]))
        return self.blank.outline(max(z, self.foot) - self.foot, self.blank.gap).buffer(-less, join_style="mitre")

    def solid(self):
        out = hull(*((self.outside(z), z) for z in self.levels))  # it is convex, so its hull is exact
        if self.foot:
            out += prism(self.outside(self.foot), 0, self.foot + 0.01)
        return out - union([self.room(h) for h in self.blank.hollows])

    def room(self, h):
        """The space of a hollow. Only the holders have enough room around them for its upright edges to be round. With a
        radius no larger than that room, it is as wide at the corners of the holder as elsewhere. A dome is
        round itself. A hollow over a dome or pad needs no bevel at its lower edge, since nothing slides into it."""
        whole, wall = box(*h.bounds), self.blank.wall
        if h.kind == "dome":
            wide = lambda by: whole.centroid.buffer((h.bounds[2] - h.bounds[0]) / 2 + by, quad_segs=ARC)
        elif h.loose:
            r = min(wall, h.loose)
            wide = lambda by: whole.buffer(-r, join_style="mitre").buffer(r + by, quad_segs=ARC)
        else:
            wide = lambda by: whole.buffer(by, join_style="mitre")
        through, foot, H = self.blank.is_open(h, self.height), self.foot, self.height
        out = [prism(wide(0), -1, H + 1 if through else h.top)]
        if foot and not h.flat:
            out += [prism(wide(foot), -1, foot), hull((wide(foot), foot), (wide(0), 2 * foot))]
        if through and self.top:
            out.append(hull((wide(0), H - self.top), (wide(self.top + 0.01), H + 0.01)))
        elif not through and h.rise:
            out.append(hull((wide(0), h.top), (wide(-h.rise) if h.flat else box(*h.ridge()), h.apex)))
        return union(out)


# --- round edges --------------------------------------------------------------------------

def smoothed(solid, block, notches=()):
    """Rounds the edges where a hollow for a holder or a finger notch meets the outside of the insert, because a sharp corner
    lifts off the bed and catches the hand.

    What a disc cannot reach in a section is cut off. The disc is as wide as the narrowest wall, a TONGUE, less the bevels on
    both of its sides. It gets smaller towards the ridge of a roof, by a quarter of the height, so that each layer still
    rests on the one below, and is the same all the way up the foot.
    """
    height, most, least = block.height, TONGUE / 2 - PAST, 0.25
    # Each opening as the height of its ridge and its outline
    openings = [(math.inf, n.shape.union(n.undercut or n.shape)) for n in notches]
    openings += [(math.inf if block.blank.is_open(h, height) else h.apex, box(*h.bounds)) for h in block.blank.hollows]
    if not openings:
        return solid
    wider = lambda z: np.interp(z, *zip(*sorted(block.bevels.items())))
    beside = max(block.bevels.values()) + GRAIN

    def corners(z):
        """What to cut off at a height, as (convex shape around a corner, what stays of that)."""
        shape, out = unary_union(section(solid, z)).simplify(GRAIN), []
        ridges = [(top, opening) for top, opening in openings if top > z]
        for ridge in {top for top, _ in ridges}:
            r = min(most - wider(z), (ridge - max(z, block.foot)) / 4)
            if r < least:
                continue
            kept = shape.buffer(-r).buffer(r, quad_segs=ARC)
            for g in pieces(shape.difference(kept.buffer(2 * GRAIN))):
                if g.area > GRAIN ** 2 and ridge == min((top for top, opening in ridges if g.distance(opening) < beside), default=None):
                    around = g.convex_hull.buffer(PAST, join_style="mitre")
                    out.append((around, around.buffer(TONGUE / 8, join_style="mitre").intersection(kept).convex_hull))
        return out

    # Between two heights with a corner point of the solid, every edge is straight. So is the change of the radius.
    bends = [z - 4 * r for z, _ in openings if z < height for r in (0, least, most)]
    levels = np.sort([*solid.to_mesh().vert_properties[:, 2], *block.bevels, *(z for z in bends if z > 0)])
    levels = levels[np.diff(levels, prepend=-1) > 2 * GRAIN]
    cut = []
    for low, high in zip(levels, [*levels[1:-1], height]):
        d = min(2 * GRAIN, (high - low) / 3)
        z0, z1 = low or -PAST, high if high < height else height + PAST
        below, above = corners(low + d), corners(high - d)
        # The same corner at both heights: the closest two first. Both faces of a corner move by 45 degrees at most.
        apart = sorted((p[0].centroid.distance(q[0].centroid), n, m) for n, p in enumerate(below) for m, q in enumerate(above))
        while apart and apart[0][0] < 1.5 * (high - low) + least:
            _, n, m = apart[0]
            cut.append(hull((below[n][0], z0), (above[m][0], z1)) - hull((below[n][1], z0), (above[m][1], z1)))
            apart = [a for a in apart if a[1] != n and a[2] != m]
    return solid - union(cut)


# --- what is printed ----------------------------------------------------------------------

def build(insert, part):
    """The solid of an insert, or of one part of it."""
    H = insert.height
    block = Block(part, H, insert.edge, part.foot)
    cx, cy, _, _ = part.frame
    pair = insert.notches[insert.parts.index(part)]
    cut = []
    for n in pair:
        cut += [prism(n.shape, -1, H + 1), flare(n.shape, H - block.top, block.top + 0.01)]
        if n.undercut:
            under, z = affinity.rotate(affinity.translate(n.undercut, -cx, -cy), -n.turn, origin=(0, 0)), H - LIP - HOOK
            hook = hull((under, -1), (under, z)) + hull((under, z), (affinity.translate(under, HOOK, 0), z + HOOK))  # it slopes back to the end of the notch
            cut.append(hook.rotate((0, 0, n.turn)).translate((cx, cy, 0)))
    solid = smoothed(block.solid() - union(cut), block, pair)
    solid = solid - union(_pockets(insert, block, box(*part.cell).buffer(block.top) if part.cell else None))
    if part.seat is not None:
        for post in part.post_outlines:
            solid += _post(part, post, H - block.top, part.seat, block.top)
    return solid


def _pockets(insert, block, bounds):
    """What to cut out for the pockets and finger slots. Equal pockets of one depth are made once."""
    H, made = insert.height, {}

    def cutter(shape, z):
        r = min(block.top, (H - z) / 2)  # a very shallow pocket keeps half its depth upright
        return prism(shape, z, H + 1) + flare(shape, H - r, r + 0.01)
    for item, pocket, slot in zip(insert.items, insert.pockets, insert.slots):
        z = insert.level(item)
        if bounds is None or pocket.intersects(bounds):
            key = form(item), z
            if key not in made:
                made[key] = cutter(form(item).pocket, z)
            yield made[key].rotate((0, 0, item.angle)).translate((item.x, item.y, 0))
        if slot is not None and (bounds is None or slot.intersects(bounds)):
            yield cutter(slot, z)


def _post(blank, post, z0, z1, b):
    """One post from z0 to z1. Its outer faces go on in line with the insert's, and its inner face is upright."""
    x, y = post.centroid.coords[0]
    angle = math.degrees(math.atan2(math.copysign(1, y), math.copysign(1, x)))
    near = affinity.rotate(post, -angle, origin=(0, 0)).bounds[0]
    r = 2.0  # rounds the two sharp corners where the inner face meets the walls

    def at(z, less):
        shape = affinity.rotate(blank.outline(z - blank.foot, blank.gap), -angle, origin=(0, 0)).intersection(box(near, -FAR, FAR, FAR))
        return affinity.rotate(shape.buffer(-r - less, join_style="mitre").buffer(r, quad_segs=ARC), angle, origin=(0, 0))
    return hull((at(z0, 0), z0), (at(z1 - b, 0), z1 - b), (at(z1, b), z1))


def brim(solid, nozzle):
    """A ring one layer high around the first layer of a part, close enough to hold it down and far enough to peel off.

    It is as wide as an even number of lines, because the slicer fills it with loops from both edges and a remainder would
    be a weak strip in the middle. A slicer prints a layer where the model reaches its middle, so a ring of 3/8 of the nozzle
    width is one layer for every first layer from a quarter to three quarters of the nozzle width.
    """
    line = FIRST_LINE.get(nozzle, 1.025 * nozzle)
    step = line - nozzle / 2 * (1 - math.pi / 4)  # neighbouring lines overlap by their round sides
    width = line + (2 * int((BRIM - line + step) / step / 2) - 1) * step + 0.05
    first = unary_union([Polygon(g.exterior) for g in section(solid, 0.01)])
    return prism(first.buffer(BRIM_GAP + width), 0, nozzle * 3 / 8) - prism(first.buffer(BRIM_GAP), -1, nozzle)


def support(blank):
    """A grid of thin ribs under each flat ceiling of a blank that is too wide for a bridge. It stands on the bed and touches nothing.

    A slicer prints a layer where the model reaches its middle. The ribs end lower than the ceiling by the thickest layer
    there is for the nozzle, so at least one layer between them stays empty, whatever the layer height. The strands of the
    ceiling sag onto the ribs, which hold them, but are not pressed on. The ribs run both ways, because the slicer chooses the
    direction of the strands.
    """
    rib, ribs = 2 * 1.025 * blank.nozzle, []  # two lines side by side
    def places(low, high):
        count = math.ceil((high - low - STRAND) / (STRAND + rib))
        step = (high - low + rib) / (count + 1)
        return [low + n * step - rib for n in range(1, count + 1)]
    for h in blank.hollows:
        ceiling = box(*h.ridge()).intersection(box(*blank.seams))
        if not h.flat or ceiling.is_empty or min(np.subtract(ceiling.bounds[2:], ceiling.bounds[:2])) <= BRIDGE:
            continue
        x0, y0, x1, y1 = ceiling.bounds
        grid = [box(x, y0, x + rib, y1) for x in places(x0, x1)] + [box(x0, y, x1, y + rib) for y in places(y0, y1)]
        ribs += [(r.intersection(ceiling.buffer(-blank.nozzle, join_style="mitre")), h.apex - LAYER * blank.nozzle) for r in grid]
    return union(prism(r, 0, top) for r, top in ribs)


def gauge(insert, part):
    """A thin ring with the exact outside of the insert or part, to try in the bin before a full print.

    It covers the floor edge, the corners and every separator holder on the walls. The bin is narrowest there. It is open in
    the middle and does not test the room for the fins, domes and pads on the floor.
    """
    height = min(insert.height, max(GAUGE, part.closed))
    block = Block(part, height)
    # A holder in the middle of the floor is inside the ring. One that a seam runs along is part of the ring's own edge.
    edge = part.sharp(0, part.gap).exterior if part.cell else Polygon().exterior
    box_of = lambda b: box(b["x"] - b["w"] / 2, b["y"] - b["d"] / 2, b["x"] + b["w"] / 2, b["y"] + b["d"] / 2)
    kept = [b for b in part.container.blocks if box_of(b).buffer(-1).intersects(edge)]
    kept = tuple({**b, "top": b["top"] + part.wall} if b["kind"] == "pad" else b for b in kept)  # the gap does not raise its ceiling
    inner = replace(part, container=replace(part.container, blocks=kept), gap=part.gap + part.wall)
    # The inside goes on above the ring, so that the grooves for the strips are closed there and the roof over them is a shell.
    tall = height + LARGE
    inside = Block(inner, tall).solid() + prism(inner.region(0, 0.0, tall).shape, -1, 0.01)
    return smoothed(block.solid(), block) - inside


def mesh(inserts, make=build, apart=0):
    """All parts in their places in the bin, as one mesh to look at. The upper tier is drawn `apart` higher."""
    out = []
    for insert in inserts:
        for part in insert.parts:
            out.append(to_trimesh(make(insert, part)))
            out[-1].apply_translation((0, 0, part.container.base + (apart if insert.name == "upper" else 0)))
    return trimesh.util.concatenate(out)
