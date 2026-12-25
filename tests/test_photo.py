import numpy as np
import pytest

from squeaky_cheese import photo
from scene import bar, lying_cylinder, photograph


def measure(img, thickness, profile, focal=26):
    cal = photo.calibrate(img.shape, photo.find_paper(img), "letter", focal)
    flat = photo.flatten(img, cal)
    boxes = photo.find_objects(flat, cal["sheet"])
    assert len(boxes) == 1
    found = [photo.outline(flat, photo.segment(flat, cal["sheet"], boxes[0])[0])]
    raw = photo.straighten(found[0])[1:]
    return raw, photo.straighten(photo.remove_parallax(found[0], cal["camera"], thickness, profile))[1:], cal


VIEWS = {"overhead": ((108, 140, 450), (108, 140)), "off-centre": ((40, 60, 500), (100, 130)), "tilted": ((108, 330, 520), (108, 140))}


@pytest.mark.parametrize("view", VIEWS)
def test_paper_and_camera_are_recovered(view):
    img, corners = photograph([(bar(108, 140, 60, 20, 5), (40, 40, 40))], *VIEWS[view])
    found = photo.find_paper(img)
    assert np.abs(found - photo._order(corners)).max() < 1.5
    cal = photo.calibrate(img.shape, found, "letter", 26)
    assert np.allclose(cal["camera"], VIEWS[view][0], atol=6)


@pytest.mark.parametrize("view", VIEWS)
@pytest.mark.parametrize("shadow", [0, 0.3])
@pytest.mark.parametrize("kind", ["flat", "round"])
def test_tall_objects_come_out_true_size(view, shadow, kind):
    solid = bar(120, 150, 80, 24, 20, 25) if kind == "flat" else lying_cylinder(95, 120, 80, 24, -35)
    img, _ = photograph([(solid, (30, 40, 170))], *VIEWS[view], shadow=shadow)
    raw, true, _ = measure(img, 20 if kind == "flat" else 24, kind)
    error = np.subtract(true, (80, 24))
    print(view, shadow, kind, "raw", np.round(raw, 1), "corrected", np.round(true, 1))
    assert np.abs(error).max() < 0.6, f"raw {raw}, corrected {true}"
