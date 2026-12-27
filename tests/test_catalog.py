"""Inserts against the SolidCraft solids in squeaky_cheese/catalog. Rebuild those with python -m squeaky_cheese.catalog."""
from dataclasses import replace

import numpy as np
import pytest
import trimesh
from manifold3d import Manifold, Mesh

from helpers import built, project
from squeaky_cheese import measure, solid
from squeaky_cheese.bins import BINS, CONTAINERS
from squeaky_cheese.blank import Blank
from squeaky_cheese.catalog import OUT


def cad(id):
    """The catalog model as one list of solids: the tub, then every holder part."""
    parts = [trimesh.load(OUT / id / "tub.stl")]
    if (OUT / id / "holders.stl").exists():
        parts += trimesh.load(OUT / id / "holders.stl").split()
    return [Manifold(Mesh(np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.uint32))) for m in parts]


def overlap(solid, parts):
    return sum((solid ^ p).volume() for p in parts)


@pytest.mark.parametrize("id", BINS)
def test_insert_clears_the_cad_model_all_the_way_down(id):
    model = cad(id)
    assert all(p.volume() > 0 for p in model)
    for *_, body in built(project(id, fit=0.4, notches=False)):
        for lift in (0.01, *np.linspace(1, CONTAINERS[id].height, 12)):  # 0.01: resting on the floor, faces not coincident
            assert overlap(body.translate((0, 0, lift)), model) < 1e-3


@pytest.mark.parametrize("id", [i for i, b in BINS.items() if b["family"] == "Drawers"])
def test_drawer_holds_the_parts_in_place(id):
    """The drawer alone stops the outer parts within 3 mm sideways and 5 mm forwards and back, except where a neighbouring part does."""
    model = cad(id)
    parts = [(part, body.translate((0, 0, 0.01))) for _, part, body in built(project(id, height=40, notches=False))]
    solids = [body for _, body in parts]
    for n, (part, body) in enumerate(parts):
        for step in ((3, 0), (-3, 0), (0, 5), (0, -5)):
            moved = body.translate((*step, 0))
            by_drawer, by_parts = overlap(moved, model) > 1, overlap(moved, solids[:n] + solids[n + 1:]) > 1
            assert by_drawer or ("middle" in part.name and by_parts), (part.name, step)


@pytest.mark.parametrize("id", [i for i, c in CONTAINERS.items() if c.ribs])
def test_ignoring_the_holders_would_collide(id):
    c = replace(CONTAINERS[id], ribs=(), blocks=())
    plain = solid.Block(Blank(c, 0.4, 0.6), c.insert_height).solid()
    assert overlap(plain.translate((0, 0, 0.01)), cad(id)) > 100


@pytest.mark.parametrize("id", BINS)
def test_catalog_is_up_to_date(id):
    """The model's holders reach exactly as far as bins.json says."""
    tub = BINS[id]["tub"]
    low, high = trimesh.load(OUT / id / "tub.stl").bounds
    _, _, x, y = CONTAINERS[id].outline(tub["height"]).bounds
    assert np.allclose(high, [x + 2.4, y + 2.4, tub["height"]], atol=1e-3)
    assert len(cad(id)) - 1 == sum(1 if r["kind"] in ("ledge", "housing") else 2 for r in tub["ribs"]) + sum(2 if b["kind"] == "gusset" else 1 for b in tub["blocks"])


def test_measuring_diagrams_show_the_current_models():
    for name, svg in measure.drawings().items():
        assert (measure.DOCS / f"{name}.svg").read_text() == svg, "run python -m squeaky_cheese.measure"


def test_multi_depth_box_shares_its_drawers():
    assert BINS["drawer-multi-shallow"]["tub"] == BINS["drawer-4"]["tub"]
    assert BINS["drawer-multi-deep"]["tub"] == BINS["drawer-2"]["tub"]


def test_full_height_bins_have_no_separator_holders():
    """Photos of real bins show smooth walls."""
    assert not any(BINS[f"organizer-{size}"]["tub"]["ribs"] for size in ("small", "large"))
