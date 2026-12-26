"""Inserts against the SolidCraft solids in squeaky_cheese/catalog. Rebuild those with python -m squeaky_cheese.catalog."""
import numpy as np
import pytest
import trimesh
from manifold3d import Manifold, Mesh

from squeaky_cheese import insert, measure
from squeaky_cheese.bins import BINS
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
    tub = BINS[id]["tub"]
    model = cad(id)
    assert all(p.volume() > 0 for p in model)
    for part in insert.parts({"items": [], "fit": 0.4}, tub):
        solid = insert.block(part, tub["insert_height"], 0.4)
        for lift in (0.01, *np.linspace(1, tub["height"], 12)):  # 0.01: resting on the floor, faces not coincident
            assert overlap(solid.translate((0, 0, lift)), model) < 1e-3


@pytest.mark.parametrize("id", [i for i, b in BINS.items() if b["family"] == "Drawers"])
def test_drawer_holds_the_parts_in_place(id):
    """The drawer alone stops the outer parts within 1 mm in every direction, except where a neighbouring part does."""
    tub, model = BINS[id]["tub"], cad(id)
    parts = insert.parts({"items": [], "fit": 0.4}, tub)
    solids = [insert.block(p, 30, 0.4).translate((0, 0, 0.01)) for p in parts]
    for n, (part, solid) in enumerate(zip(parts, solids)):
        for step in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            moved = solid.translate((*step, 0))
            by_drawer, by_parts = overlap(moved, model) > 1, overlap(moved, solids[:n] + solids[n + 1:]) > 1
            assert by_drawer or ("middle" in part["part"] and by_parts), (part["part"], step)


@pytest.mark.parametrize("id", [i for i, b in BINS.items() if b["tub"]["ribs"]])
def test_ignoring_the_holders_would_collide(id):
    tub = BINS[id]["tub"]
    plain = insert.block({**tub, "ribs": [], "blocks": []}, tub["insert_height"], 0.4)
    assert overlap(plain.translate((0, 0, 0.01)), cad(id)) > 100


@pytest.mark.parametrize("id", BINS)
def test_catalog_is_up_to_date(id):
    """The model's holders reach exactly as far as bins.json says."""
    tub = BINS[id]["tub"]
    low, high = trimesh.load(OUT / id / "tub.stl").bounds
    assert np.allclose(high, [tub["width"] / 2 + 2.4, tub["depth"] / 2 + 2.4, tub["height"]], atol=1e-3)
    assert len(cad(id)) - 1 == sum(1 if r["kind"] in ("ledge", "housing") else 2 for r in tub["ribs"]) + sum(2 if b["kind"] == "gusset" else 1 for b in tub["blocks"])


def test_measuring_diagrams_show_the_current_models():
    for name, svg in measure.drawings().items():
        assert (measure.DOCS / f"{name}.svg").read_text() == svg, "run python -m squeaky_cheese.measure"


def test_multi_depth_box_shares_its_drawers():
    assert BINS["drawer-multi-shallow"]["tub"] == BINS["drawer-4"]["tub"]
    assert BINS["drawer-multi-deep"]["tub"] == BINS["drawer-2"]["tub"]


@pytest.mark.parametrize("size", ["small", "large"])
def test_full_height_bins_have_the_holders_of_the_low_profile_bins(size):
    """The holders differ only in height."""
    low, tall = ([{**r, "top": 0} for r in BINS[f"{kind}-{size}"]["tub"]["ribs"]] for kind in ("low-profile", "organizer"))
    assert low and low == tall
