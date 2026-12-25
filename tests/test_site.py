import json
import re

import pytest

from squeaky_cheese import site
from squeaky_cheese.bins import BINS


def test_static_site_is_complete(tmp_path):
    site.build(tmp_path / "out")
    page = (tmp_path / "out/index.html").read_text()
    assert "<html data-static " in page
    for link in re.findall(r'(?:href|src)="((?:web)/[^"]+)"', page):
        assert (tmp_path / "out" / link).exists(), link
    # Served from a subfolder, so nothing may point at the root of the host.
    assert not re.findall(r'(?:href|src)="/', page)
    data = json.loads((tmp_path / "out/catalog.json").read_text())
    assert {b["id"] for b in data["bins"]} == set(BINS)
    for id in BINS:
        assert (tmp_path / f"out/catalog/{id}/tub.stl").exists() and (tmp_path / f"out/catalog/{id}/block.stl").exists()
    with pytest.raises(SystemExit):
        site.build(tmp_path / "out")
