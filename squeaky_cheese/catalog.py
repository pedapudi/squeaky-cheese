"""Builds the reference catalog: one SolidCraft model per container in bins.json.

    python -m squeaky_cheese.catalog [--solidcraft PATH] [bin ...]

Beside each model are light meshes for the web page: the tub, the holders, and the block that an
insert is cut from.

Each model has the tub, drawn as a shell around the interior, and every separator holder as a
body of its own. The interior is the subject, so the shell is a nominal 2.4 mm and the outside
of the real container is not shown. Dimensions are named parameters in the .sc file: measure a
container, change them there or in bins.json, and rebuild.

A model is kept only if its volume matches the one computed from bins.json.
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

from . import insert, measure
from .bins import BINS, SOURCES, octagon_at, section

OUT = Path(__file__).parent / "catalog"
SHELL = 2.4
TUB_COLOUR, HOLDER_COLOUR = "#d9d5cc", "#d6281e"


def holder_boxes(tub):
    """The visible parts of each holder as (name, [x, y, z], [dx, dy, dz]), inside its keep-out box.

    The keep-out sizes are the evidence. Only the split into parts is drawn from the photos: a pair is two
    fins with the separator's slot between them, a ladder the same but raised, a ledge a shelf, a housing one box.
    A gusset block is a pair of thin ribs, one on either side of a strip.
    """
    out = []
    for n, r in enumerate(tub["ribs"], 1):
        horizontal = r["wall"] in ("front", "back")
        half = (tub["depth"] if horizontal else tub["width"]) / 2
        sign = -1 if r["wall"] in ("front", "left") else 1
        z0 = {"pair": 0, "ladder": 43, "ledge": r["top"] - 8, "housing": 0}[r["kind"]]
        single = r["kind"] in ("ledge", "housing")
        fin = r["width"] if single else r["width"] / 3
        spans = [(r["at"] - r["width"] / 2, r["reach"], r["top"])]
        if not single:
            spans.append((r["at"] + r["width"] / 2 - fin, r["reach"], r["top"]))
        if "foot_reach" in r:
            spans += [(u, r["foot_reach"], r["foot_top"]) for u, _, _ in spans[:2]]
        for m, (u, reach, top) in enumerate(spans, 1):
            v = min(sign * half, sign * (half - reach))
            at, size = [u, v], [fin, reach]
            if not horizontal:
                at, size = at[::-1], size[::-1]
            out.append((f"Holder {n}.{m}", [*at, z0], [*size, top - z0]))
    for n, b in enumerate(tub["blocks"], 1):
        thick = 1.5 if b["kind"] == "gusset" else b["w"]
        for m, x in enumerate(sorted({b["x"] - b["w"] / 2, b["x"] + b["w"] / 2 - thick}), 1):
            out.append((f"Floor {n}" + (f" rib {m}" if thick < b["w"] else ""), [x, b["y"] - b["d"] / 2, 0], [thick, b["d"], b["top"]]))
    return out


def rings(shape):
    return [list(g.exterior.coords) for g in getattr(shape, "geoms", [shape]) if g.area > 0]


def page_data():
    """The container library with what the web page draws: the rim, the free floor and the holders."""
    return {"sources": SOURCES, "bins": [
        {**b, "rim": rings(octagon_at(b["tub"], b["tub"]["height"])), "floor": rings(section(b["tub"], 0)),
         "holders": holder_boxes(b["tub"]), "holders_note": b["holders"]} for b in BINS.values()]}


def outline(width, depth, corner):
    """Corner points of the tub outline, as expressions."""
    if corner == "0":
        return [[f"{x}({width})/2", f"{y}({depth})/2"] for x, y in (("-", "-"), ("", "-"), ("", ""), ("-", ""))]
    W, D, w, d = f"({width})/2", f"({depth})/2", f"(({width})/2-{corner})", f"(({depth})/2-{corner})"
    return [[w, f"-{D}"], [W, f"-{d}"], [W, d], [w, D], [f"-{w}", D], [f"-{W}", d], [f"-{W}", f"-{d}"], [f"-{w}", f"-{D}"]]


def script(tub):
    out = []
    do = lambda command, **params: out.append({"command": command, "params": params})
    lean = tub["bevel_run"] > 0
    for name in ("width", "depth", "height", *(["corner"] if tub["corner"] else []), *(["bevel_run", "bevel_rise"] if lean else [])):
        do("parameters.add", name=name, expression=f"{tub[name]} mm")
    do("parameters.add", name="shell", expression=f"{SHELL} mm")
    corner = "corner" if tub["corner"] else "0"

    def sketch(name, z, *shape):
        do("sketch.create", plane="XY", name=name, offset=z)
        do("sketch.line", points=outline(*shape), closed=True)
        do("sketch.finish")
    sketch("Outside", "-shell", "width+2*shell", "depth+2*shell", corner)
    do("solid.extrude", sketch="Outside", distance="height+shell", body_name="Tub", name="Tub")
    if lean:
        sketch("Floor", "0 mm", "width-2*bevel_run", "depth-2*bevel_run", corner)
        sketch("Above bevel", "bevel_rise", "width", "depth", corner)
        do("solid.loft", sections=[{"sketch": "Floor"}, {"sketch": "Above bevel"}], operation="cut", targets=["Tub"], name="Bevel")
        if tub["bevel_rise"] < tub["height"]:
            do("solid.extrude", sketch="Above bevel", distance="height-bevel_rise", operation="cut", targets=["Tub"], name="Walls")
    else:
        sketch("Floor", "0 mm", "width", "depth", corner)
        do("solid.extrude", sketch="Floor", distance="height", operation="cut", targets=["Tub"], name="Walls")
    names = []
    for name, at, size in holder_boxes(tub):
        do("solid.box", corner=at, length=size[0], width=size[1], height=size[2], body_name=name, name=name, operation="new")
        if name.endswith((".3", ".4")):  # the foot belongs to the fin above it
            fin = f"{name[:-1]}{int(name[-1]) - 2}"
            do("solid.combine", target=fin, tools=[name], operation="join")
        else:
            names.append(name)
    for name in names if lean else []:
        do("solid.combine", target=name, tools=["Tub"], operation="cut", keep_tools=True)
    do("appearance.assign", bodies=["Tub"], color=TUB_COLOUR)
    if names:
        do("appearance.assign", bodies=names, color=HOLDER_COLOUR)
    return {"commands": out}, names


def expected_volume(tub):
    """Shell volume from the section areas. The bevel's area is quadratic in z, so Simpson's rule is exact."""
    area = lambda z: octagon_at(tub, z).area
    rise = tub["bevel_rise"]
    cavity = area(tub["height"]) * (tub["height"] - rise) + rise / 6 * (area(0) + 4 * area(rise / 2) + area(rise))
    c = tub["corner"]
    outside = (tub["width"] + 2 * SHELL) * (tub["depth"] + 2 * SHELL) - 2 * c * c
    return outside * (tub["height"] + SHELL) - cavity


def light(mesh):
    """The same solid with coplanar triangles merged. CAD exports flat faces as thousands of them."""
    solid = Manifold(Mesh(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32)))
    return insert.to_trimesh(solid.simplify(1e-3))


def blank(tub):
    """An insert with no pockets yet, in the parts it would be printed in, as the container's page shows it."""
    return insert.mesh({"items": [], "height": tub["insert_height"], "fit": 0.4}, tub)


def example():
    """The insert in the opening picture of the web page: a line level and two sockets in the small bin."""
    ring = lambda r: [[r * np.cos(a), r * np.sin(a)] for a in np.linspace(0, 2 * np.pi, 40, endpoint=False)]
    item = {"clearance": 0.5, "finger": False, "angle": 0, "thickness": 20}
    items = [{**item, "outline": [[-40, -6.5], [40, -6.5], [40, 6.5], [-40, 6.5]], "x": 0, "y": 0, "angle": 45, "depth": 13, "finger": True},
             {**item, "outline": ring(10), "x": -20, "y": 20, "depth": 20}, {**item, "outline": ring(8.5), "x": 20, "y": -20, "depth": 20}]
    return insert.build({"items": items, "height": 34.3, "fit": 0.4}, BINS["low-profile-small"]["tub"])


def build(id, cli):
    tub, d = BINS[id]["tub"], OUT / id
    commands, names = script(tub)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "script.json").write_text(json.dumps(commands))

        def run(*args):
            r = subprocess.run([cli, *map(str, args)], capture_output=True, text=True, timeout=300)
            if r.returncode:
                raise RuntimeError(f"{id}: {' '.join(map(str, args))}\n{r.stderr[-2000:]}{r.stdout[-1000:]}")
            return r.stdout
        run("run", tmp / "script.json", "--save", tmp / "model.sc", "--out", tmp / "model.step", "--out", tmp / "model.3mf", "--quiet")
        report = json.loads(run("eval", tmp / "model.sc"))
        bodies = {b["name"]: b for b in report["bodies"]}
        volume, want = bodies["Tub"]["volume_mm3"], expected_volume(tub)
        if abs(volume - want) > 1e-6 * want or len(bodies) != 1 + len(names) or not all(b["closed"] for b in bodies.values()):
            raise RuntimeError(f"{id}: {len(bodies)} bodies, tub {volume:.1f} mm3, expected {1 + len(names)} and {want:.1f}")
        meshes = {g.metadata.get("name", n): g for n, g in trimesh.load(tmp / "model.3mf").geometry.items()}
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        for ext in ("sc", "step"):
            shutil.move(tmp / f"model.{ext}", d / f"{id}.{ext}")
        light(meshes["Tub"]).export(d / "tub.stl")
        if names:
            trimesh.util.concatenate([light(meshes[n]) for n in names]).export(d / "holders.stl")
        blank(tub).export(d / "block.stl")
    return f"{id:22} {len(names):2} holder parts   tub {volume / 1000:8.2f} cm3   (computed {want / 1000:8.2f})"


def main():
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    a.add_argument("bins", nargs="*", default=list(BINS))
    a.add_argument("--solidcraft", default=os.environ.get("SOLIDCRAFT_CLI") or shutil.which("solidcraft-cli"))
    args = a.parse_args()
    if not args.solidcraft:
        a.error("solidcraft-cli not found. Give --solidcraft PATH or set SOLIDCRAFT_CLI.")
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda id: build(id, args.solidcraft), args.bins or list(BINS)):
            print(line, flush=True)
    insert.to_trimesh(example()).export(OUT / "example.stl")
    measure.main()


if __name__ == "__main__":
    main()
