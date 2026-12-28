"""The operations on insert projects. AI agents call them as MCP tools and the web page as POST /api/<operation>, see app.py.

Both act on the same projects, so a person can watch an agent work and take over at any point.
"""
import base64
import contextlib
import functools
import io
import math
import re
import threading
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Literal

import cv2
import numpy as np
from pydantic import Field, validate_call
from shapely.geometry import Polygon

from . import drawing, objects, photo, printfile, project as store
from .arrange import arranged, beside, capacity, homes
from .bins import BINS, CONTAINERS
from .blank import usual_gap, usual_nozzle
from .check import NOTES, faults, issues
from .insert import blank_of, settled, tiers
from .limits import LIP
from .printers import PRINTERS
from .project import Project, load, new_ids

Mm = Annotated[float, Field(gt=0, le=1000)]
Bed = Annotated[float, Field(ge=100, le=1000)]
Auto = Mm | Literal["auto"]
Point = tuple[float, float]
Paper = Literal["letter", "a4", "a3", "a5", "none"]

LOCK = threading.RLock()  # held by everything that changes a project
OPS = {}


def op(picture=None, reads=False):
    """Registers a function as an operation. `picture` makes the image that agents get with a result. An operation that only
    reads does not hold up the others, because project files are replaced in one step."""
    def register(fn):
        checked = validate_call(fn)

        @functools.wraps(fn)
        def locked(**kw):
            with contextlib.nullcontext() if reads else LOCK:
                return checked(**kw)
        locked.picture = picture
        OPS[fn.__name__] = locked
        return locked
    return register


# --- results ---

def _plan(result):
    return drawing.plan(load(result["id"]))


def _photo(result):
    return photo.png(annotated(load(result["id"]), result["photo"]))


def _saved(p):
    return summary(store.save(settled(p)))


def summary(p):
    """A project as callers see it: outlines reduced to size, plus the current issues."""
    inserts = tiers(p)
    flat = lambda insert: [[round(v, 1) for v in b] for b in insert.labels]
    items = [{**store.item_json(i, ("outline", "seen")), "thickness": i.thickness, "length": round(i.size[0], 1), "width": round(i.size[1], 1)} for i in p.items]
    photos = [{k: v for k, v in ph.items() if k != "calibration"} | {"calibrated": bool(ph["calibration"])} for ph in p.photos]
    if p.upper:
        autos = p.auto, p.upper["auto"]
        labels = {"tiers": [{"tier": t.name, "stands_at": round(t.blank.container.base, 1), "height": t.height, "auto": auto, "labels": flat(t)} for t, auto in zip(inserts, autos)]}
    else:
        labels = {"labels": flat(inserts[0])}
    settings = ("id", "rev", "name", "bin", "height", "fit", "confidence", "auto", "label", "notches", "spacing", "fill", "ironing", "nozzle", "printer", "bed")
    return {**{k: getattr(p, k) for k in settings}, **labels, "parts": [t.name or b.name or "whole" for t in inserts for b in t.parts],
            "tub": {**vars(p.container), "nozzle": p.nozzle}, "items": items, "photos": photos, "issues": list(issues(p))}


# --- containers and projects ---

@op()
def list_bins() -> list:
    """Containers an insert can be made for: interior dimensions, separator holders, and the evidence for each.

    confidence, best first: cross-checked (independent sources agree), tried (printed rings
    fit and the height is measured, but the floor bevel and the lid are assumed), photo-measured (holder positions solved from
    a catalog photo, about 3 mm), estimated (some sizes assumed equal to a similar container), published (rounded sizes only)."""
    return list(BINS.values())


@op()
def list_printers() -> dict:
    """Printers by name with the width, depth and height in mm that one part can use. For others, give bed to update_project."""
    return PRINTERS


@op(reads=True)
def list_projects() -> list:
    """All insert projects."""
    return [{k: p[k] for k in ("id", "name", "bin", "rev")} for p in store.saved()]


def _put_in(p, bin):
    """The project in another container. Dimensions that were corrected for the old one are dropped."""
    if bin not in BINS:
        raise ValueError(f"No bin '{bin}'. Bins: {list(BINS)}")
    return replace(p, bin=bin, tub={}, confidence=BINS[bin]["confidence"], fit=usual_gap(CONTAINERS[bin]), auto=True, upper=p.upper if BINS[bin].get("tiers") else None)


@op()
def create_project(name: str, bin: str | None = None) -> dict:
    """Starts an insert for one container. `bin` is an id from list_bins. Without it, the first arrange() chooses the smallest
    container that holds the items, and one with confirmed dimensions if possible."""
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "insert"
    id, n = base, 2
    while (store.DATA / id).exists():
        id, n = f"{base}-{n}", n + 1
    first = bin or next(iter(BINS))
    p = _put_in(Project(id, name, first, height=0.0, fit=0.0, choose=not bin), first)
    p = replace(p, height=min(p.container.insert_height, 40), nozzle=usual_nozzle(p.container))
    if last := store.newest():  # most people have one printer
        p = replace(p, printer=last.printer, bed=last.bed)
    return _saved(p)


@op(reads=True)
def get_project(project: str) -> dict:
    """Current state of a project: bin, items, photos and issues."""
    return summary(load(project))


@op(_plan)
def update_project(project: str, name: str | None = None, bin: str | None = None, height: Auto | None = None,
                   fit: Annotated[float, Field(ge=0, le=5)] | None = None,
                   width: Mm | None = None, depth: Mm | None = None, bin_height: Mm | None = None,
                   corner: Annotated[float, Field(ge=0, le=60)] | None = None,
                   bevel_run: Annotated[float, Field(ge=0, le=60)] | None = None,
                   bevel_rise: Annotated[float, Field(ge=0, le=60)] | None = None,
                   ribs: bool | None = None, notches: bool | None = None,
                   nozzle: Annotated[float, Field(ge=0.2, le=1.2)] | None = None,
                   printer: str | None = None, bed: tuple[Bed, Bed, Bed] | None = None,
                   label: Annotated[float, Field(ge=0, le=40)] | None = None,
                   tiers: Literal[1, 2] | None = None, upper_height: Auto | None = None,
                   ironing: bool | None = None,
                   spacing: Annotated[float, Field(ge=0, le=100)] | Literal["auto"] | None = None) -> dict:
    """Changes the insert or corrects the bin's interior dimensions with measured ones.

    bin: another container, by its id from list_bins. Corrected dimensions of the old one are dropped. Call arrange() afterwards.

    height: insert height. It follows from the objects until you set it, and again after "auto". fit: gap to the bin on every side. width, depth: interior between the walls just
    above the floor bevel. bin_height: floor to rim. corner: leg of the 45 degree corner clip. bevel_run and
    bevel_rise: how far the floor bevel comes in and goes up. ribs: false if the bin has no separator holders.

    notches: two finger notches at opposite edges for lifting the insert out, on by default. They move to where the
    pockets leave room.

    label: height of the label tape, such as 9 or 12. arrange() then keeps a flat strip of this height free along the front
    and the back, and the result lists the places for labels as [x0, y0, x1, y1]. 0 for no labels.

    spacing: least clear space in mm between the long sides of neighbouring objects, where fingers take hold. Call arrange()
    after changing it. "auto" (the default) leaves 7.7 mm beside objects without a finger slot if they all fit that way, and
    either way arrange() spreads the objects up to 13 mm apart where there is room. A smaller value holds more objects. 5.2 mm
    was enough for circuit boards that lean in loose pockets. An object that cannot lean needs more.

    ironing: true to have the slicer iron the top of the insert smooth, off by default. The 3mf file carries the setting. It
    takes about half an hour more for each 100 square centimetres.

    tiers: 2 for two inserts, one above the other, in a full-height organizer bin. arrange() then divides the objects between
    them, the tallest below. The upper one stands on the lower one, or on posts in its corners where objects stand out, and
    is as much wider as the walls lean outwards. The result lists the height of each tier and the height where it stands.
    height is then the height of the lower tier and upper_height that of the upper one. export() writes both into one file.

    nozzle: diameter in mm of the nozzle that will print the insert, usually 0.4, 0.6 or 0.8. It sets the thinnest wall and
    the size of the bevels. The default is 0.6, and 0.8 for drawers and other containers longer than 256 mm.
    printer: a name from list_printers. It sets the print volume, and a larger insert is made in parts that meet at the
    separator holders, which keep the parts in place. bed: usable width, depth and height of a printer that is not listed.
    """
    p = load(project)
    given = lambda **values: {k: v for k, v in values.items() if v is not None}
    if bin:
        p = replace(p if bin == p.bin else _put_in(p, bin), choose=False)
    p = replace(p, **given(name=name, fit=fit, notches=notches, nozzle=nozzle, label=label, ironing=ironing))
    if height is not None:
        p = replace(p, auto=height == "auto", height=p.height if height == "auto" else height)
    if spacing is not None:
        p = replace(p, spacing=None if spacing == "auto" else spacing)
    if tiers == 2 and not p.upper:
        if not BINS[p.bin].get("tiers"):
            raise ValueError(f"Two tiers are only for these bins: {[b['id'] for b in BINS.values() if b.get('tiers')]}")
        p = replace(p, upper={"height": LIP, "auto": True})
    elif tiers == 1:
        p = replace(p, upper=None)
    if upper_height is not None:
        if not p.upper:
            raise ValueError("This insert has one tier. Set tiers to 2 first.")
        p = replace(p, upper={**p.upper, "auto": True} if upper_height == "auto" else {"height": upper_height, "auto": False})
    if printer:
        if printer not in PRINTERS:
            raise ValueError(f"No printer '{printer}'. Give its bed instead, or one of: {list(PRINTERS)}")
        p = replace(p, printer=printer, bed=PRINTERS[printer])
    if bed:
        p = replace(p, printer=None, bed=bed)
    measured = given(width=width, depth=depth, height=bin_height, corner=corner, bevel_run=bevel_run, bevel_rise=bevel_rise)
    if ribs is not None:
        known = BINS[p.bin]["tub"]
        measured |= {"ribs": known["ribs"] if ribs else [], "blocks": [b for b in known["blocks"] if ribs or b["kind"] in ("dome", "pad")]}
    p = replace(p, tub={**p.tub, **measured}, confidence="measured" if width and depth else p.confidence)
    c = p.container
    if min(c.width, c.depth) <= 2 * (c.corner + c.bevel_run):
        raise ValueError("Corner and bevel leave no flat floor. Check the dimensions.")
    return _saved(p)


# --- photos ---

def _calibrated(ph, img, paper, corners, focal_35):
    """The entry of a photo with the place of the paper in it, or with a note that the paper was not found."""
    if paper == "none":
        # No reference: treat the photo as flat and let the measured length set the scale in trace().
        k = 300 / max(img.shape[:2])
        sheet = [img.shape[1] * k, img.shape[0] * k]
        return {**ph, "sheet": sheet, "calibration": {"paper": "none", "sheet": sheet, "camera": None, "to_image": [[1 / k, 0, 0], [0, 1 / k, 0], [0, 0, 1]]},
                "note": "No paper: give trace() the measured length. Tilt and object height are not corrected."}
    found = corners or photo.find_paper(img)
    if found is None:
        return {**ph, "calibration": None, "note": "Paper not found. Give its four corners in photo pixels with calibrate_photo."}
    cal = photo.calibrate(img.shape, found, paper, focal_35 or ph["focal_35"])
    x, y, high = cal["camera"]
    width, depth = cal["sheet"]
    tilt = math.degrees(math.atan2(math.hypot(x - width / 2, y - depth / 2), high))
    notes = ["Check that the blue sheet edge follows the paper; if not, correct the paper corners."]
    if cal["focal_assumed"]:
        notes.append("Lens unknown, so a typical phone camera is assumed for the height correction.")
    if tilt > 20:
        notes.append("Taken well off vertical: the far side of tall objects may be hidden.")
    if high < 350:
        notes.append("Taken from close up: 60 cm or more is better.")
    return {**ph, "calibration": cal, "sheet": cal["sheet"], "corners": np.array(cal["corners"]).tolist(),
            "camera_height": round(high), "off_vertical": round(tilt), "note": " ".join(notes)}


@op(_photo)
def add_photo(project: str, path: str | None = None, data_url: str | None = None, paper: Paper = "letter") -> dict:
    """Adds a photo of objects lying on a sheet of paper, taken from above, and finds the sheet.

    Give `path` (a file on this computer) or `data_url`. All four paper corners must be visible.
    paper "none" works from any photo taken straight from above, but then trace() needs the object's length.
    """
    p = load(project)
    if bool(path) == bool(data_url):
        raise ValueError("Give either path or data_url.")
    raw = Path(path).expanduser().read_bytes() if path else base64.b64decode(data_url.split(",", 1)[-1])
    try:
        img, focal = photo.load(io.BytesIO(raw))
    except Exception:
        raise ValueError("Not a readable image. Use JPEG, PNG or WebP (convert HEIC first).")
    ph = {"id": new_ids(p.photos, "p")[0], "size": [img.shape[1], img.shape[0]], "focal_35": focal, "calibration": None}
    cv2.imwrite(str(store.folder(project) / f"{ph['id']}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    ph = _calibrated(ph, img, paper, None, None)
    return {**_saved(replace(p, photos=(*p.photos, ph))), "photo": ph["id"], "note": ph["note"]}


@op(_photo)
def calibrate_photo(project: str, photo_id: str, paper: Paper,
                    corners: Annotated[list[Point], Field(min_length=4, max_length=4)] | None = None,
                    focal_35: Annotated[float, Field(ge=10, le=300)] | None = None) -> dict:
    """Corrects the paper size, the sheet's corners (photo pixels, any order) or the 35 mm equivalent focal length.
    Outlines already traced from the photo are corrected too."""
    p = load(project)
    before = p.photo(photo_id)
    ph = _calibrated(before, cv2.imread(str(store.folder(project) / f"{photo_id}.jpg")), paper, corners, focal_35)
    p = replace(p, photos=tuple(ph if old is before else old for old in p.photos))
    if before["calibration"] and ph["calibration"]:
        move = np.linalg.inv(ph["calibration"]["to_image"]) @ np.array(before["calibration"]["to_image"])
        seen = lambda i: tuple(map(tuple, np.round(cv2.perspectiveTransform(np.array([i.seen], float), move)[0], 2).tolist()))
        p = p.with_items([objects.corrected(replace(i, seen=seen(i)), p.photos) for i in p.items if i.photo == photo_id])
    return {**_saved(p), "photo": photo_id, "note": ph["note"]}


def flattened(p, photo_id):
    """The photo as if it was taken from straight above, at photo.PX_PER_MM."""
    ph = p.photo(photo_id)
    if not ph["calibration"]:
        raise ValueError("This photo has no calibration yet. Use calibrate_photo.")
    return photo.flattened(store.folder(p.id) / f"{photo_id}.jpg", ph["calibration"])


def annotated(p, photo_id):
    """The flattened photo with the sheet, a ruler and the outlines traced from it."""
    ph = p.photo(photo_id)
    if not ph["calibration"]:
        return photo.shrunk(cv2.imread(str(store.folder(p.id) / f"{photo_id}.jpg")), 1200)
    return photo.annotated(flattened(p, photo_id), ph["sheet"], {i.id: i.seen for i in p.items if i.photo == photo_id})


@op(_photo)
def trace(project: str, photo_id: str, thickness: Mm | None = None, profile: Literal["flat", "round"] = "flat",
          name: str | None = None, box: tuple[float, float, float, float] | None = None,
          foreground: list[Point] = [], background: list[Point] = [], outline: list[Point] | None = None,
          length: Mm | None = None, width: Mm | None = None, replace: str | None = None) -> dict:
    """Turns objects in a photo into items with true-size outlines.

    thickness: how tall the object stands above the paper. Without it the items get an assumed height, and a warning
    stays until update_item() sets the real one, which also corrects the outline. profile: "round" for bodies whose widest line is at
    half their height (sockets lying down, screwdrivers, batteries), otherwise "flat". Both matter, because a tall
    object looks larger than it is and this corrects for it.
    box: x0, y0, x1, y1 around one object, in sheet mm. Without it, every object on the sheet becomes an item.
    Bright steel on white paper is easily missed, so give a box for it.
    foreground, background: points known to be object or not, to fix a bad trace.
    outline: draw the silhouette yourself instead (sheet mm, as it appears in the photo).
    length, width: caliper measurements of the object. They override the photo's scale and are the best check on it.
    replace: id of an item to trace again, keeping its position and settings.
    """
    p = load(project)
    old = p.item(replace) if replace else None
    if (foreground or background) and not (box or old):
        raise ValueError("Points need a box, or replace, to say which object they are about.")
    ph = p.photo(photo_id)
    found = _silhouettes(p, ph, box, foreground, background, outline, old)
    if not found:
        raise ValueError("Nothing found on the paper there. Try a box around the object, or foreground points on it.")
    if (length or width) and len(found) > 1:
        raise ValueError(f"{len(found)} objects found but one measurement given. Use box to pick one.")
    if not ph["calibration"]["camera"] and not length:
        raise ValueError("Without paper in the photo, the object's measured length is needed for scale.")
    names = [f"{name or 'Object'} {n}" for n in range(1, len(found) + 1)] if len(found) > 1 else [name or (old.name if old else "Object")]
    ids = [old.id] if old else new_ids(p.items, "i", len(found))
    measured = {k: v for k, v in {"length": length, "width": width}.items() if v}
    items = [_traced(old, id, name, ph, seen, sure, thickness, profile, measured) for id, name, (seen, sure) in zip(ids, names, found)]
    p = p.with_items(items) if old else p.adding(items)
    traced = [{"id": i.id, "length": round(i.size[0], 1), "width": round(i.size[1], 1), **i.trace} for i in items]
    return {**_saved(p), "photo": photo_id, "traced": traced}


def _silhouettes(p, ph, box, foreground, background, outline, old):
    """Outlines of objects as they appear on the paper, each with how sure the model is of it from 0 to 1."""
    flat = flattened(p, ph["id"])
    if outline:
        drawn = Polygon(outline).buffer(0)
        if drawn.geom_type != "Polygon" or drawn.area < 10:
            raise ValueError("The outline must be one simple shape.")
        return [(drawn, 1.0)]
    if box:
        boxes = [box]
    elif old:
        seen = np.array(old.seen)
        boxes = [(*seen.min(0), *seen.max(0))]
    else:
        boxes = photo.find_objects(flat, ph["sheet"])
    masks = [photo.segment(flat, ph["sheet"], b, foreground, background) for b in boxes]
    found = [(photo.outline(flat, mask), sure) for mask, sure in masks]
    return [(seen, sure) for seen, sure in found if seen is not None]


def _traced(old, id, name, ph, seen, sure, thickness, profile, measured):
    """An item from an outline in a photo. It keeps the place and the settings of an old one."""
    tall = thickness or objects.ASSUMED
    shape, long, wide = objects.straightened(ph, seen, tall, profile, **measured)
    trace, warnings = {}, []
    if sure <= 0.8:
        warnings.append("The outline is uncertain. Check it against the photo; add points or draw a closer box.")
    if ph["calibration"]["camera"]:
        trace = {"traced_length": round(long, 1), "traced_width": round(wide, 1)}
        off = [measured.get("length", long) / long - 1, measured.get("width", wide) / wide - 1]
        if max(map(abs, off)) > 0.03:
            warnings.append(f"Measured size differs from the photo by {100 * off[0]:+.1f}% in length and {100 * off[1]:+.1f}% in width. "
                            "Check the paper size, the blue sheet edge, the thickness and the outline.")
    if warnings:
        trace["warning"] = " ".join(warnings)
    known = dict(name=name, outline=objects.ring(shape), thickness=tall, photo=ph["id"], assumed=not thickness, profile=profile,
                 measured=measured, seen=objects.ring(seen, 2), trace=trace)
    return replace(old, **known) if old else store.Item(id=id, depth=tall, auto=True, finger=True, is_new=True, **known)


# --- items ---

@op(_plan)
def add_shape(project: str, name: str, shape: Literal["rectangle", "circle", "hexagon"], length: Mm,
              width: Mm | None = None, thickness: Mm | None = None, depth: Mm | None = None,
              corner: Annotated[float, Field(ge=0)] = 1, count: Annotated[int, Field(ge=1, le=300)] = 1) -> dict:
    """Adds an item from measurements alone, or `count` equal ones. length is the diameter of a circle or the distance across a hexagon's flats.
    thickness is the object's height as it stands in the bin. The pocket depth follows from it: an object with a finger
    slot sits flush, and one without stands out by up to 8 mm to pinch it. depth overrides this. For an open compartment
    that holds loose parts, give only depth. Short items get no finger slot, because it would take away the pocket
    that holds them."""
    if not (thickness or depth):
        raise ValueError("Give the object's thickness, or the depth of an open compartment.")
    p = load(project)
    ids = new_ids(p.items, "i", count)
    first = objects.typed(ids[0], name, shape, length, width, thickness, corner, depth)
    return {**_saved(p.adding([replace(first, id=id) for id in ids])), "added": first.id}


@op(_plan)
def update_item(project: str, item: str, name: str | None = None, x: float | None = None, y: float | None = None,
                angle: float | None = None, depth: Auto | None = None, thickness: Mm | None = None,
                clearance: Annotated[float, Field(ge=0, le=10)] | None = None, finger: bool | None = None, raised: bool | None = None,
                tier: Literal["lower", "upper", "auto"] | None = None, simple: bool | None = None,
                grip: float | Literal["auto"] | None = None, profile: Literal["flat", "round"] | None = None,
                stands: Literal["flat", "edge", "end"] | None = None, every: bool = False) -> dict:
    """Moves or adjusts an item. x, y: centre in the bin. angle: degrees anticlockwise. depth: pocket depth below the
    insert's top, or "auto" to let it follow from the thickness. clearance: gap around the outline. finger: slot across the item for lifting it out.
    grip: where the slot is, in mm along the item's length from its centre, or "auto" for the place near its balance point
    that a hand can span. simple: the pocket leaves out every gap of the outline that is too narrow for a finger.
    thickness, profile: as in trace(). For an object from a photo they also correct its outline.
    stands: for an item from add_shape, whether it lies flat, stands on its long edge or stands on end. Equal items turn with it.
    every: also change the items that are equal to this one.
    raised: with an automatic depth, the object stands 6 mm higher than others like it, to reach it among them.
    tier: which tier of an insert with two tiers holds the item. It stays there until "auto" lets arrange() choose."""
    p = load(project)
    chosen = p.item(item)
    if stands and not chosen.sizes:
        raise ValueError("Only an item from add_shape can be stood up. A traced object lies as in its photo.")
    changes = dict(name=name, x=x, y=y, angle=angle, thickness=thickness, clearance=clearance, finger=finger, raised=raised, simple=simple)
    if depth is not None:
        changes |= {"auto": True} if depth == "auto" else {"auto": False, "depth": depth}
    if thickness:
        changes["assumed"] = False
    if x is not None or y is not None:
        changes["is_new"] = False
    changes = {k: v for k, v in changes.items() if v is not None}
    if grip is not None:
        changes["grip"] = None if grip == "auto" else grip

    def changed(i):
        i = replace(objects.stood(i, stands) if stands else i, **changes)
        if i.seen and (thickness or profile):
            i = objects.corrected(replace(i, profile=profile or i.profile), p.photos)
        return i
    p = p.with_items([changed(i) for i in (p.equal(chosen) if every or stands else [chosen])])
    if tier:
        i = p.item(item)
        p = p.with_items([replace(i, tier=None) if tier == "auto" else replace(i, tier=tier, upper=tier == "upper")])
    return _saved(p)


@op(_plan)
def remove_item(project: str, item: str) -> dict:
    """Removes an item from the insert."""
    p = load(project)
    gone = p.item(item)
    return _saved(replace(p, items=tuple(i for i in p.items if i is not gone)))


@op(_plan)
def copy_item(project: str, item: str, copies: Annotated[int, Field(ge=1, le=300)] = 1) -> dict:
    """Adds copies of an item, for several equal objects. Call arrange() afterwards."""
    p = load(project)
    return _saved(p.adding([replace(p.item(item), id=id, is_new=True) for id in new_ids(p.items, "i", copies)]))


@op(_plan)
def set_count(project: str, item: str, count: Annotated[int, Field(ge=1, le=300)] | Literal["fit"]) -> dict:
    """Sets how many equal objects like this item the insert holds, and arranges all items. "fit" is as many as the container
    holds with room for fingers. It needs an insert with only this kind of object, and is applied again by a later arrange()
    until a number is set or another kind is added."""
    p = load(project)
    i = p.item(item)
    if count != "fit":
        return _saved(_laid_out(_recounted(replace(p, fill=False), i, count)))
    if not p.only_kind:
        raise ValueError("As many as fit works when the insert has one tier and holds one kind of object. Give a number instead.")
    return _saved(_laid_out(replace(p, fill=True)))


# --- layouts ---

def _recounted(p, item, count):
    """The project with this many items equal to one of its items."""
    equal = p.equal(item)
    gone = {i.id for i in equal[count:]}
    p = replace(p, items=tuple(i for i in p.items if i.id not in gone))
    return p.adding([replace(item, id=id, is_new=True) for id in new_ids(p.items, "i", count - len(equal))])


def _laid_out(p):
    """The project with its items arranged, after choosing the container if nobody has, and filling it if the person asked for as many as fit."""
    if p.choose and p.items:
        p = _housed(replace(p, choose=False))
    if p.fill:
        i = p.only_kind
        p = _recounted(p, i, max(1, capacity(p, i))) if i else replace(p, fill=False)
    return arranged(p)


def _homes(p):
    """The containers that can hold each item of a project, smallest first."""
    kinds = {(i.outline, i.clearance, i.thickness): i for i in p.items}.values()
    lists = [homes(i, p.fit) for i in kinds] or [list(BINS)]
    return [id for id in lists[0] if all(id in others for others in lists)]


def _housed(p):
    """The project in the smallest container that holds all of its items, or where it was if none does."""
    # A container whose dimensions are confirmed comes before one that has to be measured first. An insert that leaves half of
    # its bin empty is for a person to choose
    for id in sorted((id for id in _homes(p) if not CONTAINERS[id].half), key=lambda id: BINS[id]["confidence"] in NOTES):
        tried = arranged(_put_in(p, id))
        if not faults(tried) and not any(t.over for t in tiers(tried)):
            return tried
    return p


@op(reads=True)
def ways(project: str) -> list:
    """The ways in which the objects of an insert that holds one kind from add_shape can stand, and how many fit each way."""
    p = load(project)
    if not p.only_kind or not p.only_kind.sizes:
        return []
    return [{"stands": i.stands, "fits": capacity(p, i), "size": [round(v, 1) for v in i.size], "height": i.thickness}
            for i in objects.positions(p.only_kind, p.container)]


@op(reads=True)
def choices(project: str) -> dict:
    """The containers that can hold every item of a project, smallest first, and the number of parts that each printer would make of the insert."""
    p = load(project)
    blank = blank_of(p)
    return {"bins": _homes(p), "parts": {name: len(blank.parts(blank.divisions(bed)[0])) for name, bed in PRINTERS.items()}}


@op(_plan)
def arrange(project: str, keep: bool = False) -> dict:
    """Lays all items out as a starting point. Use update_item to improve on it. Objects that are pinched to lift them out
    get room for a finger between them. Equal ones get a grid in which every second one is raised.
    keep: leaves the items where they are and only finds places for the ones that were added since. If one of those finds no
    place, all items are laid out."""
    p = load(project)
    kept = beside(p) if keep else None
    return _saved(kept if kept and not faults(kept) else _laid_out(p))


@op(_plan, reads=True)
def check(project: str) -> dict:
    """Issues that would stop the insert from printing or fitting, with a plan view."""
    return summary(load(project))


@op()
def export(project: str, part: Literal["insert", "gauge"] = "insert", format: Literal["stl", "3mf"] = "3mf") -> dict:
    """Writes the printable file and returns its path. "gauge" is a thin ring with the insert's outside shape: print
    it first to confirm the fit in the bin. Both print as they stand, with the supports of the slicer off.
    Tell the person which nozzle to use and what `brim` says, and `support` if there is one. Only the 3mf file contains the brim
    and the support.

    An insert made in several parts is written as a 3mf file with one object for each part, or as a zip file with one
    stl for each. The parts may need arranging on the print bed in the slicer. The same holds for the tiers of an insert with
    two tiers. The gauge is for the lower one."""
    p = load(project)
    if part == "insert" and (found := faults(p)):
        raise ValueError("Fix these first: " + " ".join(f["message"] for f in found))
    return printfile.write(p, store.folder(project), part, format)
