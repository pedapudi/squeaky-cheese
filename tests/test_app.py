import asyncio
import json
import zipfile

import cv2
import numpy as np
import pytest
import trimesh
from mcp import Client
from starlette.testclient import TestClient

from squeaky_cheese import app
from scene import bar, lying_cylinder, photograph


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "DATA", tmp_path)
    return tmp_path


def test_agent_goes_from_photo_to_print(data):
    img, _ = photograph([(bar(70, 90, 60, 18, 12, 10), (40, 40, 40)), (lying_cylinder(140, 180, 50, 14, 80), (30, 40, 170))], (108, 140, 600), (108, 140), shadow=0.3)
    cv2.imwrite(str(data / "tools.png"), img)

    async def run():
        async with Client(app.mcp) as c:
            async def call(tool, **kw):
                r = await c.call_tool(tool, kw)
                assert not r.is_error, r.content
                return json.loads(r.content[0].text), [x.type for x in r.content[1:]]
            p, _ = await call("create_project", name="Test bin", bin="low-profile-small")
            r, images = await call("add_photo", project=p["id"], path=str(data / "tools.png"))
            assert images == ["image"] and r["photos"][0]["calibrated"]
            r, _ = await call("trace", project=p["id"], photo_id="p1", thickness=12, box=[30, 60, 110, 120], name="Bar")
            r, _ = await call("trace", project=p["id"], photo_id="p1", thickness=14, profile="round", box=[125, 145, 155, 215], name="Pin")
            assert np.allclose([[i["length"], i["width"]] for i in r["items"]], [[60, 18], [50, 14]], atol=0.7)
            r, _ = await call("arrange", project=p["id"])
            assert not [i for i in r["issues"] if i["level"] == "error"], r["issues"]
            return [(await call("export", project=p["id"], part=part, format=f))[0] for part, f in (("insert", "3mf"), ("insert", "stl"), ("gauge", "stl"))]
    for e in asyncio.run(run()):
        assert e["watertight"] and trimesh.load(e["path"], force="mesh").is_watertight


def test_measured_length_sets_scale_without_paper(data):
    img, _ = photograph([(bar(108, 140, 80, 24, 5), (40, 40, 40))], (108, 140, 800), (108, 140))
    cv2.imwrite(str(data / "x.png"), img)
    p = app.OPS["create_project"](name="n", bin="low-profile-small")["id"]
    app.OPS["add_photo"](project=p, path=str(data / "x.png"), paper="none")
    box = [70, 120, 155, 180]
    with pytest.raises(ValueError, match="length"):
        app.OPS["trace"](project=p, photo_id="p1", thickness=5, box=box)


def test_errors_block_the_insert_but_not_the_gauge(data):
    p = app.OPS["create_project"](name="n", bin="low-profile-small")["id"]
    app.OPS["add_shape"](project=p, name="big", shape="circle", length=95, depth=20)
    with pytest.raises(ValueError, match="Fix these first"):
        app.OPS["export"](project=p)
    assert app.OPS["export"](project=p, part="gauge")["watertight"]


def test_a_drawer_insert_is_exported_in_parts(data):
    p = app.OPS["create_project"](name="n", bin="drawer-4")
    assert p["nozzle"] == 0.8 and p["parts"] == ["front left", "front right", "back left", "back right"]
    e = app.OPS["export"](project="n")
    assert e["watertight"] and all(max(x["size"]) <= 256 for x in e["parts"])
    assert len(trimesh.load(e["path"]).geometry) == 4
    e = app.OPS["export"](project="n", format="stl")
    with zipfile.ZipFile(e["path"]) as z:
        assert len(z.namelist()) == 4
    p = app.OPS["update_project"](project="n", nozzle=0.4, bed=(500, 500, 300))
    assert p["nozzle"] == 0.4 and p["parts"] == ["whole"]
    with pytest.raises(ValueError):
        app.OPS["update_project"](project="n", nozzle=3)
    with pytest.raises(ValueError, match="No printer"):
        app.OPS["update_project"](project="n", printer="Typewriter")
    app.OPS["update_project"](project="n", printer="Bambu Lab H2D, H2D Pro")
    assert app.OPS["create_project"](name="next", bin="drawer-3")["printer"] == "Bambu Lab H2D, H2D Pro"
    e = app.OPS["export"](project="next")
    assert len(e["parts"]) == 4 and all(x["size"][0] <= 325 and x["size"][1] <= 320 for x in e["parts"])


def test_http_refuses_other_sites(data):
    web = TestClient(app.make_app(), base_url="http://127.0.0.1:8420")
    assert web.post("/api/list_projects", json={}).json() == []
    assert web.post("/api/list_projects", content="{}", headers={"content-type": "text/plain"}).status_code == 415
    assert web.get("/", headers={"host": "evil.example"}).status_code == 421
    assert web.get("/").status_code == 200
    assert "bin" in web.post("/api/create_project", json={"name": "x"}).json()["error"]
    p = web.post("/api/create_project", json={"name": "x", "bin": "drawer-3"}).json()["id"]
    assert web.get(f"/files/{p}/project.json").json()["rim"]
    assert web.get(f"/files/{p}/insert.stl").status_code == 200
    assert web.get("/files/..%2f..%2fetc/passwd").status_code == 404


def test_catalog_page_data_covers_every_bin():
    web = TestClient(app.make_app(), base_url="http://localhost:8420")
    c = web.get("/catalog.json").json()
    assert {b["id"] for b in c["bins"]} == set(app.BINS)
    for b in c["bins"]:
        assert b["rim"] and b["floor"] and b["evidence"]
        assert web.get(f"/catalog/{b['id']}/{b['id']}.step").status_code == 200
        assert web.get(f"/catalog/{b['id']}/holders.stl").status_code == (200 if b["holders"] else 404)


def test_projects_saved_with_a_square_bed_still_open():
    p = app.OPS["create_project"](name="old", bin="drawer-4")
    f = app.DATA / p["id"] / "project.json"
    saved = json.loads(f.read_text())
    f.write_text(json.dumps({**saved, "bed": 300}))
    assert app.OPS["update_project"](project=p["id"], fit=0.5)["bed"] == (300, 300, 250)
