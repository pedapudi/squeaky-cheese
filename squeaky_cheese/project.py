"""What a person or an agent entered: a project with its items, saved as project.json.

Both are values that never change. A change makes a new one, with dataclasses.replace. So what follows from a project can
be worked out once and kept, see insert.tiers().
"""
import json
import os
import re
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

import numpy as np

from .bins import container
from .blank import usual_nozzle
from .printers import DEFAULT

DATA = Path(os.environ.get("SQUEAKY_CHEESE_DATA", "projects")).resolve()


@dataclass(frozen=True)
class Item:
    """An object and its pocket. The outline is in millimetres with its long axis on x, centred on the origin."""
    id: str
    name: str
    outline: tuple
    thickness: float         # height of the object as it stands in the bin
    depth: float             # of the pocket, below the top of the insert
    auto: bool = False       # the depth follows from the thickness
    clearance: float = 0.5   # around the outline
    finger: bool = False     # a slot across the pocket to grasp the object, which then sits flush
    x: float = 0.0           # centre in the bin
    y: float = 0.0
    angle: float = 0.0       # degrees anticlockwise
    raised: bool = False     # stands higher than its neighbours, with an automatic depth
    simple: bool = False     # the pocket leaves out every gap of the outline that is too narrow for a finger
    grip: float | None = None  # where along its length the object is grasped, if a person chose the place
    tier: str | None = None  # "lower" or "upper" if a person chose the tier
    upper: bool = False      # the tier that it is in
    is_new: bool = False     # it has no place yet
    assumed: bool = False    # nobody gave the thickness. For a photo it is a guess, and for a compartment with loose parts its depth
    # an object entered by its sizes
    sizes: tuple | None = None   # shape, length, width, thickness, corner
    stands: str | None = None    # "flat", "edge" or "end"
    # an object from a photo
    photo: str | None = None
    profile: str | None = None   # "flat" or "round"
    seen: tuple | None = None    # the outline as it appears on the paper
    measured: dict | None = None # length and width measured by a person
    trace: dict | None = None    # sizes from the photo alone, and a warning

    @property
    def size(self):
        """Length and width of the outline."""
        return tuple(np.ptp(np.array(self.outline), axis=0).tolist())

    @property
    def kind(self):
        """Equal objects have the same kind."""
        return self.outline, self.thickness, self.clearance, self.name


@dataclass(frozen=True, eq=False)
class Project:
    id: str
    name: str
    bin: str
    height: float                 # of the insert, or of the lower tier
    fit: float                    # gap to the container on every side
    rev: int = 0
    auto: bool = False            # the height follows from the objects
    choose: bool = False          # the first arrangement chooses the container
    tub: dict = field(default_factory=dict)  # sizes of the container that a person corrected
    confidence: str = ""          # how well the sizes of the container are known
    nozzle: float | None = None
    printer: str | None = None
    bed: tuple = DEFAULT          # width, depth and height that the printer can use
    label: float = 0              # height of the label strips along the front and back, 0 for none
    notches: bool = True          # finger notches to lift the insert by
    spacing: float | None = None  # least clear space between the long sides of two objects, None for the usual one
    fill: bool = False            # the insert holds as many as fit
    ironing: bool = False         # the slicer irons the top
    upper: dict | None = None     # "height" and "auto" of a second tier
    items: tuple = ()
    photos: tuple = ()

    @property
    def container(self):
        return container(self.bin, self.tub)

    def item(self, id):
        return find(self.items, id, "item")

    def photo(self, id):
        return find(self.photos, id, "photo")

    def equal(self, item):
        """The items that are copies of this one, itself included."""
        return [i for i in self.items if i.kind == item.kind]

    @property
    def only_kind(self):
        """One of the items if all are equal and stand in one tier, or None."""
        first = self.items[0] if self.items and not self.upper else None
        return first if first and len(self.equal(first)) == len(self.items) else None

    def with_items(self, changed):
        """The project with these items in place of the ones with the same id."""
        new = {i.id: i for i in changed}
        return replace(self, items=tuple(new.get(i.id, i) for i in self.items))

    def adding(self, items):
        return replace(self, items=(*self.items, *items))


def find(things, id, kind):
    get = lambda t: t["id"] if isinstance(t, dict) else t.id
    for t in things:
        if get(t) == id:
            return t
    raise ValueError(f"No {kind} '{id}'. Have: {[get(t) for t in things]}")


def new_ids(things, letter, count=1):
    """Ids that no other thing has."""
    last = max((int((t["id"] if isinstance(t, dict) else t.id)[1:]) for t in things), default=0)
    return [f"{letter}{last + n}" for n in range(1, count + 1)]


# --- files ---

def _known(cls, saved):
    names = {f.name for f in fields(cls)}
    return {k: v for k, v in saved.items() if k in names}


def parse(saved):
    """A project from the contents of project.json."""
    ring = lambda points: tuple(map(tuple, points)) if points else None
    unknown = lambda i: {} if i["thickness"] else {"thickness": i["depth"], "assumed": True}
    items = tuple(Item(**{**_known(Item, i), **unknown(i), "outline": ring(i["outline"]), "seen": ring(i.get("seen"))}) for i in saved["items"])
    bed = saved.get("bed", DEFAULT)
    if isinstance(bed, (int, float)):  # projects saved before beds had a depth and height
        bed = (bed, bed, DEFAULT[2])
    p = Project(**{**_known(Project, saved), "items": items, "photos": tuple(saved["photos"]), "bed": tuple(bed)})
    return p if p.nozzle else replace(p, nozzle=usual_nozzle(p.container))


ALWAYS = ("auto", "clearance", "finger", "x", "y", "angle")  # what a saved item states even where it is the usual value


def item_json(item, leave_out=()):
    """An item as it is saved, without what is not set."""
    return {f.name: v for f in fields(Item) if f.name not in leave_out and ((v := getattr(item, f.name)) != f.default or f.name in ALWAYS)}


def as_json(p):
    """The contents of project.json."""
    return {**{f.name: getattr(p, f.name) for f in fields(Project)}, "items": [item_json(i) for i in p.items]}


def folder(id):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", id) or not (DATA / id / "project.json").exists():
        raise ValueError(f"No project '{id}'. Projects: {[p['id'] for p in saved()]}")
    return DATA / id


def saved():
    """The contents of every project file."""
    return [json.loads(f.read_text()) for f in sorted(DATA.glob("*/project.json"))]


def newest():
    """The project that was changed last, or None if there is none."""
    files = list(DATA.glob("*/project.json"))
    return load(max(files, key=os.path.getmtime).parent.name) if files else None


_latest = {}  # for each file the time of its last change and the project in it, so that everyone who reads it gets the same value


def load(id):
    f = folder(id) / "project.json"
    changed = f.stat().st_mtime_ns
    if _latest.get(f, (None,))[0] != changed:
        _latest[f] = changed, parse(json.loads(f.read_text()))
    return _latest[f][1]


def save(p):
    """Writes the project with the next revision. The file is replaced in one step, so that a reader never sees half of it."""
    p = replace(p, rev=p.rev + 1)
    f = DATA / p.id / "project.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.with_suffix(".tmp").write_text(json.dumps(as_json(p), indent=1))
    f.with_suffix(".tmp").replace(f)
    _latest[f] = f.stat().st_mtime_ns, p
    return p
