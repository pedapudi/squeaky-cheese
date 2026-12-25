import numpy as np
import pytest
from shapely.geometry import box

from squeaky_cheese import insert
from squeaky_cheese.bins import BINS, octagon_at, section


def project(bin="low-profile-small", items=(), **kw):
    return {"bin": bin, "tub": {}, "height": BINS[bin]["tub"]["insert_height"], "fit": 0.4, "confidence": BINS[bin]["confidence"], "items": list(items), **kw}


def item(length=40, width=20, **kw):
    return {"id": "i1", "name": "bar", "outline": list(box(-length / 2, -width / 2, length / 2, width / 2).exterior.coords)[:-1],
            "thickness": 20, "depth": 20, "clearance": 0.5, "finger": False, "x": 0, "y": 0, "angle": 0, **kw}


TUB = BINS["low-profile-small"]["tub"]


@pytest.mark.parametrize("bin", BINS)
def test_solids_are_closed_and_stay_in_the_bin(bin):
    p, tub = project(bin), BINS[bin]["tub"]
    for solid in (insert.build(p, tub), insert.gauge(p, tub)):
        mesh = insert.to_trimesh(solid)
        assert mesh.is_watertight and mesh.volume > 0
        for z in np.linspace(0.05, mesh.bounds[1][2] - 0.05, 7):
            cut = solid.slice(z).to_polygons()
            free = section(tub, z, p["fit"]).buffer(1e-3)
            assert all(free.covers(box(x, y, x, y).centroid) for ring in cut for x, y in ring)


@pytest.mark.parametrize("bin", BINS)
def test_insert_can_be_lowered_in(bin):
    """What fits at one height must also fit at every height above it."""
    tub = BINS[bin]["tub"]
    zs = np.linspace(0, tub["insert_height"] - 0.01, 40)
    for low, high in zip(zs, zs[1:]):
        assert section(tub, high).buffer(1e-6).covers(section(tub, low))


def test_insert_is_inside_the_published_bin_models():
    """Half-widths of the tightest published reference at each height (see docs/dimensions.md)."""
    for z in (0.5, 2, 5, 7.5):
        x1 = octagon_at(TUB, z, 0.4).bounds[2]
        assert x1 <= 37.73 + 0.6 * z + 0.01      # HumanCrafted insert, printed and used in the real bin
        assert x1 <= 39 + z and x1 <= 38 + 2 * z / 3  # electronsmith and pcon bin replicas


def test_gauge_is_a_thin_ring():
    solid = insert.gauge(project(), TUB)
    ring = solid.slice(7)
    assert ring.area() < 1.35 * insert.WALL * octagon_at(TUB, 7).length
    assert solid.volume() < 0.15 * insert.block(TUB, 15, 0.4).volume()


def test_pocket_has_its_depth_and_size():
    p = project(items=[item()])
    before, after = insert.build(project(), TUB).volume(), insert.build(p, TUB).volume()
    assert before - after == pytest.approx(insert.pocket(p["items"][0]).area * 20, rel=1e-3)


@pytest.mark.parametrize("change, words", [
    ({"x": 30}, "outer wall"), ({"depth": 34}, "most this insert allows"),
    ({"thickness": 40, "depth": 20}, "above the bin rim"), ({"length": 80, "x": 0}, "separator holder")])
def test_faults_are_reported(change, words):
    p = project(items=[item(**change)])
    assert any(words in i["message"] and i["level"] == "error" for i in insert.check(p, TUB))


def test_good_layout_has_no_errors():
    assert not [i for i in insert.check(project(items=[item(finger=True)]), TUB) if i["level"] == "error"]


def test_arrange_separates_items():
    p = project(items=[item(id=f"i{n}", length=30, width=15) for n in range(4)])
    insert.arrange(p, TUB)
    assert not [i for i in insert.check(p, TUB) if i["level"] == "error"]
