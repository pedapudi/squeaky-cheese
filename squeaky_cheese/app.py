"""One set of operations on insert projects, offered two ways: as MCP tools for AI agents
and as POST /api/<operation> for the web page. Both act on the same projects, so a person
can watch an agent work and take over at any point.
"""
import argparse
import base64
import functools
import inspect
import io
import json
import math
import os
import re
import threading
import zipfile
from pathlib import Path
from typing import Annotated, Literal

import cv2
import numpy as np
import trimesh
import uvicorn
from mcp.server.mcpserver import Image, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import Field, ValidationError, validate_call
from shapely import affinity
from shapely.geometry import Polygon
from shapely.ops import unary_union
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles

from . import insert, photo
from .bins import BINS, octagon_at
from .printers import DEFAULT, PRINTERS
from .catalog import OUT as CATALOG, holder_boxes, page_data, rings

DATA = Path(os.environ.get("SQUEAKY_CHEESE_DATA", "projects")).resolve()
WEB = Path(__file__).parent / "web"
LOCK = threading.RLock()
OPS = {}

mcp = MCPServer("squeaky-cheese", instructions="""Designs 3D-printable inserts for Milwaukee Packout bins from photos.
Usual order: list_bins, create_project, add_photo, trace, arrange or update_item, check, export.
Millimetres throughout. In the bin, the origin is the centre, x is right and y is up in the plan view.
In a photo, coordinates are millimetres on the paper sheet, x right and y down from its top left corner.
Look at every returned image: confirm that the green outline follows the object before you use it.
Ask the person for the object's thickness, and for its length if they can measure it. Do not guess
them from the photo without saying so. Ask which printer and nozzle they have, and set both with
update_project (list_printers has the names); an insert larger than the print bed is made in parts that meet at the separator holders. A person may be editing the same project in the web page.""")

Mm = Annotated[float, Field(gt=0, le=1000)]
Bed = Annotated[float, Field(ge=100, le=1000)]
Point = tuple[float, float]


def op(show=None):
    """Registers a function as an operation. `show` names an image that agents get with the result."""
    def register(fn):
        checked = validate_call(fn)

        @functools.wraps(fn)
        def locked(**kw):
            with LOCK:
                return checked(**kw)
        OPS[fn.__name__] = locked

        @functools.wraps(fn)
        def tool(**kw):
            result = locked(**kw)
            text = json.dumps(result)
            return [text, Image(data=show(result), format="png")] if show else text
        tool.__signature__ = inspect.signature(fn).replace(return_annotation=inspect.Signature.empty)
        tool.__annotations__ = {k: v for k, v in fn.__annotations__.items() if k != "return"}
        mcp.add_tool(tool)
        return locked
    return register


# --- projects on disk ---------------------------------------------------------------------

def _dir(project):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", project) or not (DATA / project / "project.json").exists():
        raise ValueError(f"No project '{project}'. Projects: {[p['id'] for p in _all()]}")
    return DATA / project


def _all():
    return [json.loads(f.read_text()) for f in sorted(DATA.glob("*/project.json"))]


def _load(project):
    p = json.loads((_dir(project) / "project.json").read_text())
    if isinstance(p.get("bed"), (int, float)):  # projects saved before beds had a depth and height
        p["bed"] = (p["bed"], p["bed"], DEFAULT[2])
    return p


def _save(p):
    p["rev"] += 1
    f = DATA / p["id"] / "project.json"
    f.with_suffix(".tmp").write_text(json.dumps(p, indent=1))
    f.with_suffix(".tmp").replace(f)
    return p


def _find(things, id, kind):
    return next((t for t in things if t["id"] == id), None) or _raise(f"No {kind} '{id}'. Have: {[t['id'] for t in things]}")


def _raise(text):
    raise ValueError(text)


def _new_id(things, letter):
    return f"{letter}{1 + max([int(t['id'][1:]) for t in things], default=0)}"


def tub_of(p):
    tub = {**BINS[p["bin"]]["tub"], **p["tub"]}
    return {**tub, "nozzle": p.get("nozzle") or insert.nozzle_for(tub)}


def _summary(p):
    """A project as callers see it: outlines reduced to size, plus the current issues."""
    tub = tub_of(p)
    items = []
    for i in p["items"]:
        length, width = np.ptp(np.array(i["outline"]), axis=0)
        items.append({**{k: v for k, v in i.items() if k not in ("outline", "seen")}, "length": round(float(length), 1), "width": round(float(width), 1)})
    photos = [{k: v for k, v in ph.items() if k != "calibration"} | {"calibrated": bool(ph["calibration"])} for ph in p["photos"]]
    return {**{k: p[k] for k in ("id", "rev", "name", "bin", "height", "fit", "confidence")}, **{k: p.get(k, True) for k in ("notches", "vents", "tabs")},
            "nozzle": tub["nozzle"], "printer": p.get("printer"), "bed": p.get("bed", DEFAULT), "parts": [part.get("part", "whole") for part in insert.parts(p, tub)], "tub": tub,
            "items": items, "photos": photos, "issues": insert.check(p, tub)}


def _png(img):
    return cv2.imencode(".png", img)[1].tobytes()


def _plan(result):
    p = _load(result["id"])
    return _png(insert.draw(p, tub_of(p)))


# --- operations ---------------------------------------------------------------------------

@op()
def list_bins() -> list:
    """Containers an insert can be made for: interior dimensions, separator holders, and the evidence for each.

    confidence, best first: cross-checked (independent sources agree), photo-measured (holder positions solved from
    a catalog photo, about 3 mm), estimated (some sizes assumed equal to a similar container), published (rounded sizes only)."""
    return list(BINS.values())


@op()
def list_printers() -> dict:
    """Printers by name with the width, depth and height in mm that one part can use. For others, give bed to update_project."""
    return PRINTERS


@op()
def list_projects() -> list:
    """All insert projects."""
    return [{k: p[k] for k in ("id", "name", "bin", "rev")} for p in _all()]


@op()
def create_project(name: str, bin: str) -> dict:
    """Starts an insert for one container. `bin` is an id from list_bins."""
    b = BINS.get(bin) or _raise(f"No bin '{bin}'. Bins: {list(BINS)}")
    # A new project starts with the printer of the project changed last, since most people have one printer.
    last = _load(max(files, key=os.path.getmtime).parent.name) if (files := list(DATA.glob("*/project.json"))) else {}
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "insert"
    id, n = base, 2
    while (DATA / id).exists():
        id, n = f"{base}-{n}", n + 1
    (DATA / id).mkdir(parents=True)
    # 0.4 mm per side takes up printing error and the spread between published bin models.
    return _summary(_save({"id": id, "rev": 0, "name": name, "bin": bin, "tub": {}, "confidence": b["confidence"],
                           "height": min(b["tub"]["insert_height"], 34.3), "fit": 0.4, "nozzle": insert.nozzle_for(b["tub"]),
                           "printer": last.get("printer"), "bed": last.get("bed", DEFAULT), "items": [], "photos": []}))


@op()
def get_project(project: str) -> dict:
    """Current state of a project: bin, items, photos and issues."""
    return _summary(_load(project))


@op(show=_plan)
def update_project(project: str, name: str | None = None, height: Mm | None = None,
                   fit: Annotated[float, Field(ge=0, le=5)] | None = None,
                   width: Mm | None = None, depth: Mm | None = None, bin_height: Mm | None = None,
                   corner: Annotated[float, Field(ge=0, le=60)] | None = None,
                   bevel_run: Annotated[float, Field(ge=0, le=60)] | None = None,
                   bevel_rise: Annotated[float, Field(ge=0, le=60)] | None = None,
                   ribs: bool | None = None, notches: bool | None = None, vents: bool | None = None,
                   tabs: bool | None = None, nozzle: Annotated[float, Field(ge=0.2, le=1.2)] | None = None,
                   printer: str | None = None, bed: tuple[Bed, Bed, Bed] | None = None) -> dict:
    """Changes the insert or corrects the bin's interior dimensions with measured ones.

    height: insert height. fit: gap to the bin on every side. width, depth: interior between the walls just
    above the floor bevel. bin_height: floor to rim. corner: leg of the 45 degree corner clip. bevel_run and
    bevel_rise: how far the floor bevel comes in and goes up. ribs: false if the bin has no separator holders.

    notches: two finger notches at opposite edges for lifting the insert out. They move to where the pockets leave room.
    vents: holes that let air in under the insert as it is lifted. tabs: thin tabs at the corners of the exported file
    that hold them on the print bed; the person cuts them off after printing. All three are on by default.

    nozzle: diameter in mm of the nozzle that will print the insert, usually 0.4, 0.6 or 0.8. It sets the thinnest wall and
    the size of the bevels. The default is 0.6, and 0.8 for drawers and other containers longer than 256 mm.
    printer: a name from list_printers. It sets the print volume, and a larger insert is made in parts that meet at the
    separator holders, which keep the parts in place. bed: usable width, depth and height of a printer that is not listed.
    """
    p = _load(project)
    for k, v in {"name": name, "height": height, "fit": fit, "notches": notches, "vents": vents, "tabs": tabs, "nozzle": nozzle}.items():
        if v is not None:
            p[k] = v
    if printer:
        p["bed"], p["printer"] = PRINTERS.get(printer) or _raise(f"No printer '{printer}'. Give its bed instead, or one of: {list(PRINTERS)}"), printer
    if bed:
        p["bed"], p["printer"] = bed, None
    measured = {k: v for k, v in {"width": width, "depth": depth, "height": bin_height, "corner": corner,
                                  "bevel_run": bevel_run, "bevel_rise": bevel_rise}.items() if v is not None}
    if ribs is not None:
        measured.update({k: BINS[p["bin"]]["tub"][k] if ribs else [] for k in ("ribs", "blocks")})
    p["tub"].update(measured)
    if width and depth:
        p["confidence"] = "measured"
    t = tub_of(p)
    if min(t["width"], t["depth"]) <= 2 * (t["corner"] + t["bevel_run"]):
        raise ValueError("Corner and bevel leave no flat floor. Check the dimensions.")
    return _summary(_save(p))


def _photo_image(result):
    return _png(annotated(result["id"], result["photo"]))


def _set_calibration(ph, img, paper, corners, focal_35):
    if paper == "none":
        # No reference: treat the photo as flat and let the measured length set the scale in trace().
        k = 300 / max(img.shape[:2])
        ph["sheet"] = [img.shape[1] * k, img.shape[0] * k]
        ph["calibration"] = {"paper": "none", "sheet": ph["sheet"], "camera": None, "to_image": [[1 / k, 0, 0], [0, 1 / k, 0], [0, 0, 1]]}
        ph["note"] = "No paper: give trace() the measured length. Tilt and object height are not corrected."
        return
    found = corners or photo.find_paper(img)
    if found is None:
        ph["calibration"], ph["note"] = None, "Paper not found. Give its four corners in photo pixels with calibrate_photo."
        return
    cal = photo.calibrate(img.shape, found, paper, focal_35 or ph["focal_35"])
    x, y, H = cal["camera"]
    w, h = cal["sheet"]
    tilt = math.degrees(math.atan2(math.hypot(x - w / 2, y - h / 2), H))
    ph.update(calibration=cal, sheet=cal["sheet"], corners=np.array(cal["corners"]).tolist(),
              camera_height=round(H), off_vertical=round(tilt))
    ph["note"] = " ".join(filter(None, [
        "Check that the blue sheet edge follows the paper; if not, correct the paper corners.",
        "Lens unknown, so a typical phone camera is assumed for the height correction." if cal["focal_assumed"] else "",
        "Taken well off vertical: the far side of tall objects may be hidden." if tilt > 20 else "",
        "Taken from close up: 60 cm or more is better." if H < 350 else ""]))


@op(show=_photo_image)
def add_photo(project: str, path: str | None = None, data_url: str | None = None,
              paper: Literal["letter", "a4", "a3", "a5", "none"] = "letter") -> dict:
    """Adds a photo of objects lying on a sheet of paper, taken from above, and finds the sheet.

    Give `path` (a file on this computer) or `data_url`. All four paper corners must be visible.
    paper "none" works from any photo taken straight from above, but then trace() needs the object's length.
    """
    p = _load(project)
    if bool(path) == bool(data_url):
        raise ValueError("Give either path or data_url.")
    raw = Path(path).expanduser().read_bytes() if path else base64.b64decode(data_url.split(",", 1)[-1])
    try:
        img, focal = photo.load(io.BytesIO(raw))
    except Exception:
        raise ValueError("Not a readable image. Use JPEG, PNG or WebP (convert HEIC first).")
    ph = {"id": _new_id(p["photos"], "p"), "size": [img.shape[1], img.shape[0]], "focal_35": focal, "calibration": None}
    cv2.imwrite(str(_dir(project) / f"{ph['id']}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
    _set_calibration(ph, img, paper, None, None)
    p["photos"].append(ph)
    return {**_summary(_save(p)), "photo": ph["id"], "note": ph["note"]}


@op(show=_photo_image)
def calibrate_photo(project: str, photo_id: str, paper: Literal["letter", "a4", "a3", "a5", "none"],
                    corners: Annotated[list[Point], Field(min_length=4, max_length=4)] | None = None,
                    focal_35: Annotated[float, Field(ge=10, le=300)] | None = None) -> dict:
    """Corrects the paper size, the sheet's corners (photo pixels, any order) or the 35 mm equivalent focal length."""
    p = _load(project)
    ph = _find(p["photos"], photo_id, "photo")
    img = cv2.imread(str(_dir(project) / f"{photo_id}.jpg"))
    _set_calibration(ph, img, paper, corners, focal_35)
    return {**_summary(_save(p)), "photo": photo_id, "note": ph["note"]}


@functools.lru_cache(maxsize=4)
def _flat(file, mtime, cal):
    return photo.flatten(cv2.imread(file), json.loads(cal))


def flat_photo(p, ph):
    if not ph["calibration"]:
        raise ValueError("This photo has no calibration yet. Use calibrate_photo.")
    f = _dir(p["id"]) / f"{ph['id']}.jpg"
    return _flat(str(f), f.stat().st_mtime, json.dumps(ph["calibration"]))


def annotated(project, photo_id):
    """The flattened photo with the sheet, a ruler and the outlines traced from it."""
    p = _load(project)
    ph = _find(p["photos"], photo_id, "photo")
    if not ph["calibration"]:
        img = cv2.imread(str(_dir(project) / f"{photo_id}.jpg"))
        k = 1200 / max(img.shape[:2])
        return cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    img = flat_photo(p, ph).copy()
    px = lambda pts: np.round((np.asarray(pts) + photo.MARGIN) * photo.PX_PER_MM).astype(np.int32)
    w, h = ph["sheet"]
    cv2.polylines(img, [px([(0, 0), (w, 0), (w, h), (0, h)])], True, (255, 120, 0), 2)
    for axis, end in ((0, w), (1, h)):
        for v in range(0, int(end) + 1, 20):
            at = px([(v, -3) if axis == 0 else (-12, v)])[0]
            cv2.putText(img, str(v), at.tolist(), 0, 0.6, (255, 120, 0), 2, cv2.LINE_AA)
    for i in p["items"]:
        if i.get("photo") == photo_id:
            cv2.polylines(img, [px(i["seen"])], True, (0, 200, 0), 2, cv2.LINE_AA)
            cv2.putText(img, i["id"], px(i["seen"]).min(0).tolist(), 0, 1, (0, 140, 0), 2, cv2.LINE_AA)
    return img


def _add_item(p, name, outline, thickness, extra=None, depth=None):
    depth = depth or min(thickness, p["height"] - insert.WALL)
    item = {"id": _new_id(p["items"], "i"), "name": name, "outline": np.round(np.array(outline.exterior.coords)[:-1], 3).tolist(),
            "thickness": thickness, "depth": round(depth, 2), "clearance": 0.5, "finger": True, "x": 0.0, "y": 0.0, "angle": 0.0, **(extra or {})}
    p["items"].append(item)
    return item


@op(show=_photo_image)
def trace(project: str, photo_id: str, thickness: Mm, profile: Literal["flat", "round"] = "flat",
          name: str | None = None, box: tuple[float, float, float, float] | None = None,
          foreground: list[Point] = [], background: list[Point] = [], outline: list[Point] | None = None,
          length: Mm | None = None, width: Mm | None = None, replace: str | None = None) -> dict:
    """Turns objects in a photo into items with true-size outlines.

    thickness: how tall the object stands above the paper. profile: "round" for bodies whose widest line is at
    half their height (sockets lying down, screwdrivers, batteries), otherwise "flat". Both matter, because a tall
    object looks larger than it is and this corrects for it.
    box: x0, y0, x1, y1 around one object, in sheet mm. Without it, every object on the sheet becomes an item.
    Bright steel on white paper is easily missed, so give a box for it.
    foreground, background: points known to be object or not, to fix a bad trace.
    outline: draw the silhouette yourself instead (sheet mm, as it appears in the photo).
    length, width: caliper measurements of the object. They override the photo's scale and are the best check on it.
    replace: id of an item to trace again, keeping its position and settings.
    """
    p = _load(project)
    ph = _find(p["photos"], photo_id, "photo")
    flat = flat_photo(p, ph)
    if outline:
        found = [(Polygon(outline).buffer(0), 1.0)]
        if found[0][0].geom_type != "Polygon" or found[0][0].area < 10:
            raise ValueError("The outline must be one simple shape.")
    else:
        boxes = [box] if box else photo.find_objects(flat, ph["sheet"])
        if replace and not box:
            seen = np.array(_find(p["items"], replace, "item")["seen"])
            boxes = [(*seen.min(0), *seen.max(0))]
        found = []
        for b in boxes:
            mask, sure = photo.segment(flat, ph["sheet"], b, foreground, background)
            if (seen := photo.outline(flat, mask)) is not None:
                found.append((seen, sure))
    if not found:
        raise ValueError("Nothing found on the paper there. Try a box around the object, or foreground points on it.")
    if (foreground or background) and not (box or replace):
        raise ValueError("Points need a box, or replace, to say which object they are about.")
    if (length or width) and len(found) > 1:
        raise ValueError(f"{len(found)} objects found but one measurement given. Use box to pick one.")
    camera = ph["calibration"]["camera"]
    if not camera and not length:
        raise ValueError("Without paper in the photo, the object's measured length is needed for scale.")
    traced = []
    for n, (seen, sure) in enumerate(found):
        true = photo.remove_parallax(seen, camera, thickness, profile) if camera else seen
        shape, L, W = photo.straighten(true)
        info = {"traced_length": round(L, 1), "traced_width": round(W, 1)} if camera else {}
        warnings = [] if sure > 0.8 else ["The outline is uncertain. Check it against the photo; add points or draw a closer box."]
        kx = length / L if length else 1
        ky = width / W if width else (kx if not camera else 1)
        shape = affinity.scale(shape, kx, ky, origin=(0, 0))
        if camera and max(abs(kx - 1), abs(ky - 1)) > 0.03:
            warnings.append(f"Measured size differs from the photo by {100 * (kx - 1):+.1f}% in length and {100 * (ky - 1):+.1f}% in width. "
                               "Check the paper size, the blue sheet edge, the thickness and the outline.")
        if warnings:
            info["warning"] = " ".join(warnings)
        measured = {k: v for k, v in {"length": length, "width": width}.items() if v}
        extra = {"photo": photo_id, "profile": profile, "measured": measured, "seen": np.round(np.array(seen.exterior.coords)[:-1], 2).tolist(), "trace": info}
        if replace:
            item = _find(p["items"], replace, "item")
            item.update(extra, thickness=thickness, outline=np.round(np.array(shape.exterior.coords)[:-1], 3).tolist())
            if name:
                item["name"] = name
        else:
            label = name or "Item"
            item = _add_item(p, f"{label} {n + 1}" if len(found) > 1 else label, shape, thickness, extra)
        traced.append({"id": item["id"], "length": round(L * kx, 1), "width": round(W * ky, 1), **info})
    return {**_summary(_save(p)), "photo": photo_id, "traced": traced}


@op(show=_plan)
def add_shape(project: str, name: str, shape: Literal["rectangle", "circle", "hexagon"], length: Mm,
              width: Mm | None = None, thickness: Mm | None = None, depth: Mm | None = None,
              corner: Annotated[float, Field(ge=0)] = 1) -> dict:
    """Adds an item from measurements alone. length is the diameter of a circle or the distance across a hexagon's flats.
    thickness is the object's height; the pocket is that deep unless depth says otherwise. For an open compartment
    that holds loose parts, give only depth. Short items get no finger slot, because it would take away the pocket
    that holds them; let them stand proud instead by giving a depth below the thickness."""
    if not (thickness or depth):
        raise ValueError("Give the object's thickness, or the depth of an open compartment.")
    p = _load(project)
    if shape == "rectangle":
        w = width or length
        r = min(corner, 0.49 * min(length, w))
        poly = Polygon([(length / 2 - r, w / 2 - r), (r - length / 2, w / 2 - r), (r - length / 2, r - w / 2), (length / 2 - r, r - w / 2)]).buffer(r)
    else:
        n, r = (96, length / 2) if shape == "circle" else (6, length / math.sqrt(3))
        poly = Polygon([(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)])
    item = _add_item(p, name, poly, thickness, {"finger": bool(thickness) and length >= 2 * insert.FINGER}, depth)
    return {**_summary(_save(p)), "added": item["id"]}


@op(show=_plan)
def update_item(project: str, item: str, name: str | None = None, x: float | None = None, y: float | None = None,
                angle: float | None = None, depth: Mm | None = None, thickness: Mm | None = None,
                clearance: Annotated[float, Field(ge=0, le=10)] | None = None, finger: bool | None = None) -> dict:
    """Moves or adjusts an item. x, y: centre in the bin. angle: degrees anticlockwise. depth: pocket depth below the
    insert's top. clearance: gap around the outline. finger: slot across the middle for lifting the item out."""
    p = _load(project)
    changes = dict(name=name, x=x, y=y, angle=angle, depth=depth, thickness=thickness, clearance=clearance, finger=finger)
    _find(p["items"], item, "item").update({k: v for k, v in changes.items() if v is not None})
    return _summary(_save(p))


@op(show=_plan)
def remove_item(project: str, item: str) -> dict:
    """Removes an item from the insert."""
    p = _load(project)
    p["items"].remove(_find(p["items"], item, "item"))
    return _summary(_save(p))


@op(show=_plan)
def arrange(project: str) -> dict:
    """Lays all items out in rows as a starting point. Use update_item to improve on it."""
    p = _load(project)
    insert.arrange(p, tub_of(p))
    return _summary(_save(p))


@op(show=_plan)
def check(project: str) -> dict:
    """Issues that would stop the insert from printing or fitting, with a plan view."""
    return _summary(_load(project))


@op()
def export(project: str, part: Literal["insert", "gauge"] = "insert", format: Literal["stl", "3mf"] = "3mf") -> dict:
    """Writes the printable file and returns its path. "gauge" is a thin ring with the insert's outside shape: print
    it first to confirm the fit in the bin. Both print as they stand, without supports. Tell the person to cut off the
    corner tabs if the file has them, and which nozzle to use.

    An insert made in several parts is written as a 3mf file with one object for each part, or as a zip file with one
    stl for each. The parts may need arranging on the print bed in the slicer."""
    p = _load(project)
    errors = [i["message"] for i in insert.check(p, tub_of(p)) if i["level"] == "error"]
    if errors and part == "insert":
        raise ValueError("Fix these first: " + " ".join(errors))
    meshes = {}
    for t in insert.parts(p, tub_of(p)):
        solid = (insert.build if part == "insert" else insert.gauge)(p, t)
        if p.get("tabs", True):
            solid = insert.tabs(solid, p, t)
        mesh = insert.to_trimesh(solid)
        _, _, w, d = insert.frame(t)
        if insert.fits(p, 2 * w, 2 * d) == 2:  # turned in the file, because slicers do not turn parts by default
            mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, (0, 0, 1)))
        if "cell" in t:  # side by side, 10 mm apart
            mesh.apply_translation((max((m.bounds[1][0] for m in meshes.values()), default=-10) + 10 - mesh.bounds[0][0], -mesh.bounds[:, 1].mean(), 0))
        meshes[t.get("part", part)] = mesh
    f = _dir(project) / f"{project}-{part}.{format}"
    if len(meshes) == 1:
        mesh.export(f)
    elif format == "3mf":
        trimesh.Scene(meshes).export(f)
    else:
        f = f.with_suffix(".zip")
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for name, m in meshes.items():
                z.writestr(f"{project}-{part}-{name.replace(' ', '-')}.stl", m.export(file_type="stl"))
    return {"path": str(f), "nozzle": tub_of(p)["nozzle"], "parts": [{"part": name, "size": np.round(m.extents, 1).tolist()} for name, m in meshes.items()],
            "volume_cm3": round(sum(m.volume for m in meshes.values()) / 1000, 1), "watertight": all(bool(m.is_watertight) for m in meshes.values())}


# --- web ----------------------------------------------------------------------------------

@mcp.custom_route("/api/{name}", methods=["POST"])
async def call(request):
    # Requiring JSON makes browsers ask permission before another site can post here, and none is given.
    if request.headers.get("content-type", "").split(";")[0] != "application/json":
        return JSONResponse({"error": "Send application/json."}, 415)
    fn = OPS.get(request.path_params["name"])
    if not fn:
        return JSONResponse({"error": f"Operations: {list(OPS)}"}, 404)
    try:
        return JSONResponse(await run_in_threadpool(fn, **await request.json()))
    except ValidationError as e:
        return JSONResponse({"error": "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())}, 400)
    except (ValueError, OSError) as e:
        return JSONResponse({"error": str(e)}, 400)


@mcp.custom_route("/catalog.json", methods=["GET"])
def catalog(request):
    return JSONResponse(page_data())


@mcp.custom_route("/files/{project}/{name}", methods=["GET"])
def files(request):
    """Live views of a project: raw state, photos, plan and mesh, plus exported files."""
    project, name = request.path_params["project"], request.path_params["name"]
    try:
        with LOCK:
            p, d = _load(project), _dir(project)
            if name == "project.json":
                tub = tub_of(p)
                drawn = []
                for i in p["items"]:
                    shape = unary_union([s for s, _ in insert.cuts({**p, "items": [i]}, tub)])
                    lines = insert.contours(shape, i["depth"], max(tub["width"], tub["depth"]) / 60)
                    drawn.append({"item": i["id"], "pocket": rings(insert.pocket(i)), "shape": rings(shape), "contours": [rings(c) for c in lines]})
                parts = insert.parts(p, tub)
                notches = [n for part in parts for n in insert.notches(p, part)]
                level = lambda z: [r for part in parts for r in rings(insert.free(part, p["height"], z, p["fit"]))]
                return JSONResponse({**p, "printers": PRINTERS, "bed": p.get("bed", DEFAULT), "tub": tub, "seams": insert.seams(p, tub), "parts": len(parts), "issues": insert.check(p, tub), "cuts": drawn, "holders": holder_boxes(tub), "rim": rings(octagon_at(tub, tub["height"])),
                                     "top": level(p["height"] - 0.01), "floor": level(0),
                                     "openings": [rings(s) for s in [n for n, *_ in notches] + [v for part in parts for v in insert.vents(p, part)]],
                                     "undercuts": [rings(u) for _, u, _ in notches if u]})
            if name == "plan.png":
                return Response(_png(insert.draw(p, tub_of(p))), media_type="image/png")
            if m := re.fullmatch(r"(p\d+)-flat\.jpg", name):
                img = flat_photo(p, _find(p["photos"], m[1], "photo"))
                return Response(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes(), media_type="image/jpeg")
            if name in ("insert.stl", "gauge.stl"):
                return Response(insert.mesh(p, tub_of(p), insert.build if name[0] == "i" else insert.gauge).export(file_type="stl"), media_type="model/stl")
        if re.fullmatch(rf"p\d+\.jpg|{project}-(insert|gauge)\.(stl|3mf|zip)", name) and (d / name).exists():
            return FileResponse(d / name, filename=None if name.endswith("jpg") else name)
        return JSONResponse({"error": "Not found"}, 404)
    except ValueError as e:
        return JSONResponse({"error": str(e)}, 404)


@mcp.custom_route("/", methods=["GET"])
async def index(request):
    return FileResponse(WEB / "index.html")


class HostCheck:
    """Refuses requests addressed to other host names, so a web site cannot reach this server by renaming itself."""
    def __init__(self, app, hosts):
        self.app, self.hosts = app, hosts

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            host = dict(scope["headers"]).get(b"host", b"").decode().rsplit(":", 1)[0]
            if host not in self.hosts:
                return await JSONResponse({"error": f"Unknown host {host}"}, 421)(scope, receive, send)
        await self.app(scope, receive, send)


def make_app(host="127.0.0.1", port=8420):
    names = ["127.0.0.1", "localhost", host]
    allowed = [f"{n}:*" for n in names]
    app = mcp.streamable_http_app(stateless_http=True, json_response=True, max_request_body_size=64 << 20,
                                  transport_security=TransportSecuritySettings(allowed_hosts=allowed, allowed_origins=[f"http://{a}" for a in allowed]))
    app.mount("/web", StaticFiles(directory=WEB))
    app.mount("/catalog", StaticFiles(directory=CATALOG))
    return HostCheck(app, names)


def main():
    a = argparse.ArgumentParser(description="Photo-to-insert designer for Packout bins")
    a.add_argument("--host", default="127.0.0.1", help="address to listen on; use this computer's LAN address to upload from a phone")
    a.add_argument("--port", type=int, default=8420)
    args = a.parse_args()
    DATA.mkdir(parents=True, exist_ok=True)
    print(f"Web page  http://{args.host}:{args.port}\nMCP       http://{args.host}:{args.port}/mcp\nProjects  {DATA}")
    uvicorn.run(make_app(args.host, args.port), host=args.host, port=args.port, log_level="warning")
