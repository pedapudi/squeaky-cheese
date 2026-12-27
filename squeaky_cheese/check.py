"""What would stop an insert from printing, fitting or holding its items, in words."""
import functools
import math

import numpy as np
from shapely.geometry import Point

from .arrange import homes, spot
from .bins import BINS
from .blank import pieces
from .insert import form, tiers
from .limits import FINGER, GRAIN, GRIP, PINCH, REACH, WALL

NOTES = {
    "tried": "The bevel at the floor and the room under the lid are assumed to equal those of the low-profile bins. The fit gauge shows whether the bevel is right. Measure how far the lid reaches in before you use the full height.",
    "photo-measured": "The positions of the separator holders were measured on photos and may be off by about 3 mm. Print the fit gauge before the insert.",
    "estimated": "Some dimensions of this container are assumed to equal those of a similar one. Measure the container, or print the fit gauge before the insert.",
    "published": "Only rounded sizes are published for this container, and its floor may be narrower than its rim. Measure the container, or print the fit gauge before the insert."}


def _issue(level, message, item=None):
    return {"level": level, "item": item and item.id, "message": message}


@functools.lru_cache(8)
def issues(project):
    """Every fault ("error") and doubt ("warning") as {"level", "item", "message"}."""
    out = []
    for insert in tiers(project):
        found = [*_size(insert), *_pockets(insert), *_fingers(insert), *_seams(insert)]
        if project.upper:
            if insert.parts[1:]:
                found.append(_issue("error", "it does not fit on the print bed in one part, and the posts between the tiers cannot carry several."))
            if not insert.items:
                found.append(_issue("warning", "it has no objects."))
            found = [{**i, "message": f"{insert.name.capitalize()} tier: {i['message']}"} for i in found]
        out += found
    if project.confidence in NOTES:
        out.append(_issue("warning", NOTES[project.confidence]))
    return tuple(out)


def faults(project):
    """The issues that keep an insert from being printed."""
    return [i for i in issues(project) if i["level"] == "error"]


def _size(insert):
    """Faults of the insert as a whole."""
    H, blank, tallest = insert.height, insert.blank, insert.project.bed[2]
    if H > blank.container.insert_height + blank.container.spare + GRAIN:
        yield _issue("warning", f"The insert is {_too_high(blank.container, H)}")
    if H > tallest:
        yield _issue("error", f"The insert is {H:.0f} mm tall and the printer builds up to {tallest:.0f} mm.")
    if H < blank.closed:
        yield _issue("error", f"The grooves for the strips on the floor cut an insert of {H:.1f} mm into pieces. Make it at least {math.ceil(blank.closed)} mm tall.")


def _too_high(container, top):
    most = container.insert_height + container.spare
    return f"{top - most:.1f} mm higher than fits in this container, which is {container.base + most:.1f} mm above the floor."


def too_large(insert):
    """The items that this container cannot hold at any angle, whatever the height of the insert. Their other faults follow from this."""
    top = max(insert.height, insert.blank.container.insert_height)
    widest = insert.blank.region(top - GRAIN, WALL - GRAIN, top)
    answers = {}
    for i, pocket in zip(insert.items, insert.pockets):
        if not widest.shape.contains(pocket):
            f = form(i)
            if f not in answers:
                answers[f] = spot(f.pocket, widest) is None
            if answers[f]:
                yield i


def _pockets(insert):
    H, container = insert.height, insert.blank.container
    large = {i.id for i in too_large(insert)}
    doubts = {}  # warnings, each with the items that it applies to, so the texts suit one item and several
    doubt = lambda text, item: doubts.setdefault(text, []).append(item)
    near = insert.neighbours(WALL - 0.05)  # a wall that is thinner by less than this prints like the full one
    for n, (i, pocket) in enumerate(zip(insert.items, insert.pockets)):
        if i.assumed:
            doubt("the height is not known, so it may not fit under the lid. A photo from above cannot show it, and it corrects the traced size.", i)
        if i.id in large:
            length, width = i.size
            yield _issue("error", f"{i.name}: {length:.0f} x {width:.0f} mm is too large for this container at any angle.{_elsewhere(i, insert.blank.gap)}", i)
            continue
        z = insert.level(i)
        if z < WALL - GRAIN:
            yield _issue("error", f"{i.name}: pocket is {i.depth:.1f} mm deep. The most this insert allows is {H - WALL:.1f} mm.", i)
        area = insert.room(max(z, 0), WALL - GRAIN).shape
        if not area.contains(pocket):
            x0, y0, x1, y1 = area.bounds
            far = max(area.distance(Point(c)) for g in pieces(pocket.difference(area)) for c in g.exterior.coords)
            holder = "a post under the upper tier" if insert.blank.post_outlines and insert.blank.seat is not None else "a separator holder"
            yield _issue("error", f"{i.name}: pocket cuts {far:.1f} mm into the outer wall, a corner, {holder} or the hollow over a raised part of the floor. "
                                  f"At its floor (z = {z:.1f}) the free area spans {x1 - x0:.1f} x {y1 - y0:.1f} mm.", i)
        for other, gap in near.get(n, ()):
            if other > n:
                yield _issue("error", f"{i.name} and {insert.items[other].name}: " + ("pockets overlap." if gap == 0 else f"only {gap:.1f} mm of wall between pockets."), i)
        if i.assumed:
            continue
        top = z + i.thickness
        if top > container.insert_height + container.spare + GRAIN:
            why = (f" The place is over a holder or another raised part, so the pocket starts {z:.1f} mm above the floor of the bin. If there is no other "
                   "place, this set is too large for the container: leave out an object, or choose a larger container.") if i.auto and not i.raised and z > WALL + 0.1 else ""
            doubt(_too_high(container, top) + why, i)
        out = i.thickness - i.depth
        if out < min(PINCH, i.thickness / 2) / 2 and not i.finger:
            grip = f"only {out:.1f} mm stands out of the pocket to grip." if out > 0 else "fully below the surface, with nothing to grip."
            doubt(f"{grip} Add a finger slot or make the pocket shallower.", i)
    for text, items in doubts.items():
        yield _issue("warning", f"{_all(items)}: {text}", items[0])


def _all(items):
    return items[0].name + (f" and {len(items) - 1} more" if len(items) > 1 else "")


def _elsewhere(item, gap):
    names = [BINS[id]["name"] for id in homes(item, gap)]
    more = f"; and {len(names) - 3} more" if len(names) > 3 else ""
    return f" It fits these: {'; '.join(names[:3])}{more}." if names else " None of the containers here holds it."


def _fingers(insert):
    """Room for the hand: beside the objects, at the edge to lift the insert, and for the labels that tell what is where."""
    least = insert.project.spacing
    if tight := insert.tight(REACH if least is None else least):
        space, item = min(tight, key=lambda t: t[0])
        others = [i for _, i in tight if i is not item]
        if least is None:
            text = f"There is little room for a finger beside {_all([item, *others])}: {space:.1f} mm. {REACH:.1f} mm was enough for circuit boards that can lean in their pockets."
        else:
            text = f"There is {space:.1f} mm beside {_all([item, *others])}, less than the spacing of {least:g} mm. Use fewer objects or a smaller spacing."
        yield _issue("warning", text + (" Take out the higher objects first." if any(i.raised for i in insert.items) else ""), item)
    if insert.project.notches and not any(too_large(insert)):
        for part, pair in zip(insert.parts, insert.notches):
            if not pair:
                name, corners = (f"the {part.name} part", "") if part.cell else ("the insert", " or corners")
                yield _issue("warning", f"There is no room for the finger notches that lift {name} out. Leave {FINGER} x {GRIP} mm free at two opposite edges{corners}.")
    if insert.project.label and not insert.labels:
        yield _issue("warning", f"There is no flat place at least {FINGER} mm long for a label. Use fewer objects, a lower label strip, or no finger notches.")


def _seams(insert):
    large = {i.id for i in too_large(insert)} if insert.slivers else ()
    for item, thin in insert.slivers:
        if item.id not in large:
            x, y = np.array(thin.centroid.coords[0])
            yield _issue("error", f"{item.name}: leaves less than {WALL:.1f} mm of wall beside a seam between parts, near x = {x:.0f}, y = {y:.0f}. "
                                  "Move the pocket clear of the seam or squarely across it.", item)
