import asyncio
import json
import zipfile
from xml.etree import ElementTree

import cv2
import numpy as np
import pytest
import trimesh
from mcp import Client
from starlette.testclient import TestClient

from squeaky_cheese import app, project
from squeaky_cheese.bins import BINS
from squeaky_cheese.ops import OPS
from scene import bar, lying_cylinder, photograph


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(project, "DATA", tmp_path)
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
    p = OPS["create_project"](name="n", bin="low-profile-small")["id"]
    OPS["add_photo"](project=p, path=str(data / "x.png"), paper="none")
    box = [70, 120, 155, 180]
    with pytest.raises(ValueError, match="length"):
        OPS["trace"](project=p, photo_id="p1", thickness=5, box=box)


def test_errors_block_the_insert_but_not_the_gauge(data):
    p = OPS["create_project"](name="n", bin="low-profile-small")["id"]
    OPS["add_shape"](project=p, name="big", shape="circle", length=95, depth=20)
    with pytest.raises(ValueError, match="Fix these first"):
        OPS["export"](project=p)
    assert OPS["export"](project=p, part="gauge")["watertight"]


def test_a_drawer_insert_is_exported_in_parts(data):
    p = OPS["create_project"](name="n", bin="drawer-4")
    assert p["nozzle"] == 0.8 and p["parts"] == ["front left", "front right", "back left", "back right"]
    e = OPS["export"](project="n")
    assert e["watertight"] and all(max(x["size"]) <= 256 for x in e["parts"])
    assert len(trimesh.load(e["path"]).geometry) == 8  # each part and its brim
    e = OPS["export"](project="n", format="stl")
    with zipfile.ZipFile(e["path"]) as z:
        assert len(z.namelist()) == 4
    p = OPS["update_project"](project="n", nozzle=0.4, bed=(500, 500, 300))
    assert p["nozzle"] == 0.4 and p["parts"] == ["whole"]
    with pytest.raises(ValueError):
        OPS["update_project"](project="n", nozzle=3)
    with pytest.raises(ValueError, match="No printer"):
        OPS["update_project"](project="n", printer="Typewriter")
    OPS["update_project"](project="n", printer="Bambu Lab H2D, H2D Pro")
    assert OPS["create_project"](name="next", bin="drawer-3")["printer"] == "Bambu Lab H2D, H2D Pro"
    e = OPS["export"](project="next")
    assert len(e["parts"]) == 4 and all(x["size"][0] <= 325 and x["size"][1] <= 320 for x in e["parts"])


def test_http_refuses_other_sites(data):
    web = TestClient(app.make_app(), base_url="http://127.0.0.1:8420")
    assert web.post("/api/list_projects", json={}).json() == []
    assert web.post("/api/list_projects", content="{}", headers={"content-type": "text/plain"}).status_code == 415
    assert web.get("/", headers={"host": "evil.example"}).status_code == 421
    assert web.get("/").status_code == 200
    assert "name" in web.post("/api/create_project", json={}).json()["error"]
    p = web.post("/api/create_project", json={"name": "x", "bin": "drawer-3"}).json()["id"]
    assert web.get(f"/files/{p}/project.json").json()["views"][0]["rim"]
    assert web.get(f"/files/{p}/insert.stl").status_code == 200
    assert web.get("/files/..%2f..%2fetc/passwd").status_code == 404


def test_catalog_page_data_covers_every_bin():
    web = TestClient(app.make_app(), base_url="http://localhost:8420")
    c = web.get("/catalog.json").json()
    assert {b["id"] for b in c["bins"]} == set(BINS)
    for b in c["bins"]:
        assert b["rim"] and b["floor"] and b["evidence"]
        assert web.get(f"/catalog/{b['id']}/{b['id']}.step").status_code == 200
        assert web.get(f"/catalog/{b['id']}/holders.stl").status_code == (200 if b["holders"] else 404)


def test_projects_saved_with_a_square_bed_still_open():
    p = OPS["create_project"](name="old", bin="drawer-4")
    f = project.DATA / p["id"] / "project.json"
    saved = json.loads(f.read_text())
    f.write_text(json.dumps({**saved, "bed": 300}))
    assert OPS["update_project"](project=p["id"], fit=0.5)["bed"] == (300, 300, 250)


def test_height_follows_the_objects_until_it_is_set():
    p = OPS["create_project"](name="auto", bin="low-profile-small")["id"]
    low = OPS["add_shape"](project=p, name="flat", shape="rectangle", length=30, width=10, thickness=5)
    tall = OPS["add_shape"](project=p, name="board", shape="rectangle", length=18, width=5, thickness=22)
    assert low["auto"] and low["height"] < tall["height"]
    fixed = OPS["update_project"](project=p, height=30)
    assert fixed["height"] == 30 and not fixed["auto"]
    deep = OPS["update_item"](project=p, item="i2", depth=9)
    assert [i["depth"] for i in deep["items"] if i["id"] == "i2"] == [9]
    OPS["update_item"](project=p, item="i2", depth="auto")
    again = OPS["update_project"](project=p, height="auto")
    assert again["auto"] and again["height"] == tall["height"] and again["items"] == tall["items"]


def test_many_equal_objects_with_labels():
    p = OPS["create_project"](name="boards", bin="low-profile-large")["id"]
    OPS["update_project"](project=p, label=9)
    one = OPS["add_shape"](project=p, name="board", shape="rectangle", length=17.8, width=4.6, thickness=22.5, corner=0.5, count=10)
    assert len(OPS["copy_item"](project=p, item=one["items"][0]["id"], copies=30)["items"]) == 40
    done = OPS["arrange"](project=p)
    assert len({i["id"] for i in done["items"]}) == 40 and len(done["labels"]) == 4
    assert not [i for i in done["issues"] if i["level"] == "error"]


def test_two_tiers_from_one_request_to_one_file():
    p = OPS["create_project"](name="stack", bin="organizer-large")["id"]
    assert OPS["update_project"](project=p, tiers=2, label=9)["tiers"][1]["auto"]
    OPS["add_shape"](project=p, name="board", shape="rectangle", length=17.8, width=4.6, thickness=22.5, corner=0.5, count=64)
    done = OPS["arrange"](project=p)
    low, up = done["tiers"]
    assert low["stands_at"] == 0 and up["stands_at"] > low["height"] and len(low["labels"]) == len(up["labels"]) == 4
    made = OPS["export"](project=p)
    assert [m["part"] for m in made["parts"]] == ["lower tier", "upper tier"] and made["watertight"]
    assert made["parts"][1]["size"][0] > made["parts"][0]["size"][0]  # the walls lean outwards
    with zipfile.ZipFile(made["path"]) as z:
        assert z.read("3D/3dmodel.model").count(b'name="brim"') == 2
    assert len(OPS["export"](project=p, part="gauge")["parts"]) == 1
    assert OPS["update_project"](project=p, upper_height=25)["tiers"][1]["height"] == 25
    one = OPS["update_project"](project=p, tiers=1)
    assert "tiers" not in one and "labels" in one
    shallow = OPS["create_project"](name="shallow", bin="low-profile-large")["id"]
    with pytest.raises(ValueError, match="Two tiers"):
        OPS["update_project"](project=shallow, tiers=2)


def test_spacing_can_be_set_and_goes_back_to_automatic():
    p = OPS["create_project"](name="boards", bin="low-profile-small")["id"]
    OPS["add_shape"](project=p, name="board", shape="rectangle", length=17.8, width=4.6, thickness=22.5, count=22)
    OPS["update_project"](project=p, label=9)
    warned = lambda: [i["message"] for i in OPS["arrange"](project=p)["issues"] if "finger beside" in i["message"] or "spacing" in i["message"]]
    assert OPS["check"](project=p)["spacing"] is None and len(warned()) == 1
    assert OPS["update_project"](project=p, spacing=5)["spacing"] == 5 and not warned()
    assert OPS["update_project"](project=p, spacing="auto")["spacing"] is None and len(warned()) == 1


def test_ironing_is_optional_and_leaves_the_brim_out():
    p = OPS["create_project"](name="smooth", bin="organizer-large")["id"]
    OPS["add_shape"](project=p, name="board", shape="rectangle", length=17.8, width=4.6, thickness=22.5, count=16)

    def settings(**export):
        with zipfile.ZipFile(OPS["export"](project=p, **export)["path"]) as z:
            root = ElementTree.fromstring(z.read("Metadata/model_settings.config"))
        find = lambda e: next((m.get("value") for m in e.findall("metadata") if m.get("key") == "ironing_type"), None)
        return {find(o) for o in root.findall("object")}, [find(o) for o in root.iter("part")], len(root.findall("object"))
    OPS["arrange"](project=p)
    assert settings()[0] == {None}
    OPS["update_project"](project=p, ironing=True)
    assert settings() == ({"topmost"}, [None, "no ironing"], 1)
    assert settings(part="gauge")[0] == {None}
    OPS["update_project"](project=p, tiers=2)
    OPS["arrange"](project=p)
    assert settings()[0] == {"top", "topmost"}
    OPS["update_project"](project=p, ironing=False)
    assert settings()[0] == {None}
