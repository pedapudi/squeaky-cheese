"""Inserts against the SolidCraft solids in squeaky_cheese/catalog. Rebuild those with python -m squeaky_cheese.catalog."""
import numpy as np
import pytest
import trimesh
from manifold3d import Manifold, Mesh

from squeaky_cheese import insert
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
    parts, solid = cad(id), insert.block(tub, tub["insert_height"], 0.4)
    assert all(p.volume() > 0 for p in parts)
    for lift in (0.01, *np.linspace(1, tub["height"], 12)):  # 0.01: resting on the floor, faces not coincident
        assert overlap(solid.translate((0, 0, lift)), parts) < 1e-3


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
    assert len(cad(id)) - 1 == sum(1 if r["kind"] == "ledge" else 2 for r in tub["ribs"]) + len(tub["blocks"])
