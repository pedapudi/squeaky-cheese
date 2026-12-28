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

from . import solid
from .bins import BINS, CLIP, CONTAINERS
from .blank import usual_gap, usual_nozzle
from .insert import Insert, blank_of
from .page import holder_boxes
from .project import Item, Project

OUT = Path(__file__).parent / "catalog"
SHELL = 2.4
TUB_COLOUR, HOLDER_COLOUR = "#d9d5cc", "#d6281e"


def outline(width, depth, corner):
    """Corner points of the tub outline, as expressions."""
    if corner == "0":
        return [[f"{x}({width})/2", f"{y}({depth})/2"] for x, y in (("-", "-"), ("", "-"), ("", ""), ("-", ""))]
    W, D, w, d = f"({width})/2", f"({depth})/2", f"(({width})/2-{corner})", f"(({depth})/2-{corner})"
    return [[w, f"-{D}"], [W, f"-{d}"], [W, d], [w, D], [f"-{w}", D], [f"-{W}", d], [f"-{W}", f"-{d}"], [f"-{w}", f"-{D}"]]


def script(container):
    """The SolidCraft commands for the model of a container, and the names of its holder bodies."""
    c, out = container, []
    do = lambda command, **params: out.append({"command": command, "params": params})
    out_at_rim = -c.inset(c.height)
    for name in ("width", "depth", "height", *(["corner"] if c.corner else []), *(["bevel_run", "bevel_rise"] if c.bevel_run else [])):
        do("parameters.add", name=name, expression=f"{getattr(c, name)} mm")
    do("parameters.add", name="shell", expression=f"{SHELL} mm")
    corner = "corner" if c.corner else "0"
    rim = ("width", "depth", corner)
    if out_at_rim:
        do("parameters.add", name="out_at_rim", expression=f"{out_at_rim:.6f} mm")  # how far the walls lean out from the bevel to the rim
        rim = ("width+2*out_at_rim", "depth+2*out_at_rim", f"(corner+out_at_rim*{CLIP:.6f})")

    def sketch(name, z, *shape):
        do("sketch.create", plane="XY", name=name, offset=z)
        do("sketch.line", points=outline(*shape), closed=True)
        do("sketch.finish")
    sketch("Outside", "-shell", f"{rim[0]}+2*shell", f"{rim[1]}+2*shell", rim[2])
    do("solid.extrude", sketch="Outside", distance="height+shell", body_name="Tub", name="Tub")
    if c.bevel_run:
        sketch("Floor", "0 mm", "width-2*bevel_run", "depth-2*bevel_run", corner)
        sketch("Above bevel", "bevel_rise", "width", "depth", corner)
        do("solid.loft", sections=[{"sketch": "Floor"}, {"sketch": "Above bevel"}], operation="cut", targets=["Tub"], name="Bevel")
        if out_at_rim:
            sketch("Rim", "height", *rim)
            do("solid.loft", sections=[{"sketch": "Above bevel"}, {"sketch": "Rim"}], operation="cut", targets=["Tub"], name="Walls")
        elif c.bevel_rise < c.height:
            do("solid.extrude", sketch="Above bevel", distance="height-bevel_rise", operation="cut", targets=["Tub"], name="Walls")
    else:
        sketch("Floor", "0 mm", "width", "depth", corner)
        do("solid.extrude", sketch="Floor", distance="height", operation="cut", targets=["Tub"], name="Walls")
    names = []
    for name, at, size, taper in holder_boxes(c):
        if name.startswith("Dome"):
            middle = [at[0] + size[0] / 2, at[1] + size[1] / 2, at[2]]
            do("solid.cylinder", base=middle, radius=size[0] / 2, height=size[2], body_name=name, name=name, operation="new")
        elif any(taper):
            for level, k in ("foot", 0), ("top", 1):
                x0, y0, x1, y1 = (v + k * t for v, t in zip((at[0], at[1], at[0] + size[0], at[1] + size[1]), np.multiply(taper, (1, 1, -1, -1))))
                do("sketch.create", plane="XY", name=f"{name} {level}", offset=at[2] + k * size[2])
                do("sketch.line", points=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], closed=True)
                do("sketch.finish")
            do("solid.loft", sections=[{"sketch": f"{name} foot"}, {"sketch": f"{name} top"}], operation="new", body_name=name, name=name)
        else:
            do("solid.box", corner=at, length=size[0], width=size[1], height=size[2], body_name=name, name=name, operation="new")
        if name.endswith((".3", ".4")):  # the foot belongs to the fin above it
            fin = f"{name[:-1]}{int(name[-1]) - 2}"
            do("solid.combine", target=fin, tools=[name], operation="join")
        else:
            names.append(name)
    for name in names if c.bevel_run else []:
        do("solid.combine", target=name, tools=["Tub"], operation="cut", keep_tools=True)
    do("appearance.assign", bodies=["Tub"], color=TUB_COLOUR)
    if names:
        do("appearance.assign", bodies=names, color=HOLDER_COLOUR)
    return {"commands": out}, names


def expected_volume(container):
    """Shell volume from the section areas. Those of the bevel and the walls are quadratic in z, so Simpson's rule is exact."""
    c, area = container, lambda z: container.outline(z).area
    between = lambda a, b: (b - a) / 6 * (area(a) + 4 * area((a + b) / 2) + area(b))
    cavity = between(0, c.bevel_rise) + between(c.bevel_rise, c.height)
    out = -c.inset(c.height)
    leg = c.corner and c.corner + out * CLIP
    outside = (c.width + 2 * (out + SHELL)) * (c.depth + 2 * (out + SHELL)) - 2 * leg * leg
    return outside * (c.height + SHELL) - cavity


def light(mesh):
    """The same solid with coplanar triangles merged. CAD exports flat faces as thousands of them."""
    return solid.to_trimesh(Manifold(Mesh(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32))))


def empty(id):
    """An insert with no pockets yet, in the parts it would be printed in, as the container's page shows it."""
    c = CONTAINERS[id]
    p = Project(id, id, id, height=c.insert_height, fit=usual_gap(c), nozzle=usual_nozzle(c))
    return solid.mesh([Insert(blank_of(p), (), p.height, p)])


def example():
    """The insert in the opening picture of the web page: a line level and two sockets in the small bin."""
    ring = lambda r: tuple((r * np.cos(a), r * np.sin(a)) for a in np.linspace(0, 2 * np.pi, 40, endpoint=False))
    bar = ((-40, -6.5), (40, -6.5), (40, 6.5), (-40, 6.5))
    items = (Item("i1", "Line level", bar, thickness=20, depth=13, finger=True, angle=45),
             Item("i2", "Socket", ring(10), thickness=20, depth=20, x=-20, y=20), Item("i3", "Socket", ring(8.5), thickness=20, depth=20, x=20, y=-20))
    c = CONTAINERS["low-profile-small"]
    p = Project("example", "Example", "low-profile-small", height=34.3, fit=usual_gap(c), nozzle=usual_nozzle(c), items=items)
    return solid.mesh([Insert(blank_of(p), items, p.height, p)])


def build(id, cli):
    container, d = CONTAINERS[id], OUT / id
    commands, names = script(container)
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
        volume, want = bodies["Tub"]["volume_mm3"], expected_volume(container)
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
        empty(id).export(d / "block.stl")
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
    example().export(OUT / "example.stl")


if __name__ == "__main__":
    main()
