"""The operations behind the web page's steps: what goes in, which way it lies, how many, and where it goes."""
import cv2
import numpy as np
import pytest
from shapely.geometry import Polygon
from starlette.testclient import TestClient

from squeaky_cheese import app, ops, project
from scene import bar, photograph


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(project, "DATA", tmp_path)
    return tmp_path


def errors(p):
    return [i["message"] for i in p["issues"] if i["level"] == "error"]


def boards(bin="low-profile-small"):
    id = ops.create_project(name="Boards", bin=bin)["id"]
    ops.update_project(project=id, label=9)
    ops.add_shape(project=id, name="Board", shape="rectangle", length=22.5, width=17.8, thickness=4.6)
    return id


def test_height_given_after_tracing_corrects_the_outline(data):
    img, _ = photograph([(bar(70, 90, 60, 18, 30, 10), (40, 40, 40))], (108, 140, 600), (108, 140), shadow=0.3)
    cv2.imwrite(str(data / "tools.png"), img)
    id = ops.create_project(name="Bar", bin="drawer-3")["id"]
    ops.add_photo(project=id, path=str(data / "tools.png"))
    p = ops.trace(project=id, photo_id="p1", box=[30, 60, 110, 120])
    unknown = lambda p: any("height is not known" in i["message"] for i in p["issues"])
    assert unknown(p) and not errors(p)
    p = ops.update_item(project=id, item="i1", thickness=30)
    assert np.allclose([p["items"][0]["length"], p["items"][0]["width"]], [60, 18], atol=0.7)
    assert not unknown(p)


def test_as_many_as_fit_follows_the_container():
    id = boards()
    ops.update_item(project=id, item="i1", stands="end")
    p = ops.set_count(project=id, item="i1", count="fit")
    small = len(p["items"])
    assert small > 12 and not p["issues"]
    ops.update_project(project=id, bin="low-profile-large")
    p = ops.arrange(project=id)
    assert len(p["items"]) > 1.8 * small and not p["issues"]
    p = ops.set_count(project=id, item="i1", count=10)
    assert len(p["items"]) == 10 and not p["fill"]
    ops.add_shape(project=id, name="Bit", shape="hexagon", length=6.35, thickness=25)
    with pytest.raises(ValueError, match="one kind"):
        ops.set_count(project=id, item="i1", count="fit")


def test_ways_to_stand_say_how_many_fit():
    id = boards()
    ways = {w["stands"]: w for w in ops.ways(project=id)}
    assert list(ways) == ["flat", "edge", "end"]
    assert ways["end"]["fits"] > ways["edge"]["fits"] > ways["flat"]["fits"]
    p = ops.update_item(project=id, item="i1", stands="end")
    assert [p["items"][0][k] for k in ("length", "width", "thickness")] == [17.8, 4.6, 22.5]
    p = ops.set_count(project=id, item="i1", count="fit")
    assert len(p["items"]) == ways["end"]["fits"]


def test_a_change_can_apply_to_every_equal_object():
    id = boards()
    ops.set_count(project=id, item="i1", count=3)
    p = ops.update_item(project=id, item="i2", name="XIAO", every=True)
    assert [i["name"] for i in p["items"]] == ["XIAO"] * 3


def test_choices_list_containers_and_parts():
    id = ops.create_project(name="Bar", bin="drawer-3")["id"]
    ops.add_shape(project=id, name="Bar", shape="rectangle", length=200, width=30, thickness=20)
    c = ops.choices(project=id)
    assert "low-profile-small" not in c["bins"] and "drawer-3" in c["bins"]
    assert c["parts"]["Bambu Lab A1 mini"] > c["parts"]["Bambu Lab H2D, H2D Pro"] >= 1


def test_page_data_describes_every_pocket():
    id = ops.create_project(name="Bar", bin="drawer-3")["id"]
    ops.add_shape(project=id, name="Bar", shape="rectangle", length=200, width=30, thickness=20)
    ops.arrange(project=id)
    web = TestClient(app.make_app(), base_url="http://127.0.0.1:8420")
    page = web.get(f"/files/{id}/project.json").json()
    (view,), (item,) = page["views"], page["items"]
    cut, = view["cuts"]
    look = view["looks"][cut["look"]]
    assert cut["item"] == item["id"] and look["either"] is None and look["grip"][0] == 0
    ring, *_ = web.get(f"/files/{id}/places.json?item={item['id']}&angle=90").json()  # where the centre of the pocket may go
    assert Polygon(ring).area > 1000 and len(page["outlines"][item["outline"]]) >= 4


def test_first_arrangement_chooses_the_smallest_container():
    id = ops.create_project(name="Bar")["id"]
    ops.add_shape(project=id, name="Bar", shape="rectangle", length=200, width=30, thickness=20)
    p = ops.arrange(project=id)
    assert not errors(p) and p["bin"] == ops.choices(project=id)["bins"][0]
    ops.add_shape(project=id, name="Bolt", shape="circle", length=8, thickness=20)
    assert ops.arrange(project=id)["bin"] == p["bin"]


def test_new_paper_size_corrects_traced_outlines(data):
    img, _ = photograph([(bar(70, 90, 60, 18, 30, 10), (40, 40, 40))], (108, 140, 600), (108, 140), shadow=0.3)
    cv2.imwrite(str(data / "tools.png"), img)
    id = ops.create_project(name="Bar", bin="drawer-3")["id"]
    ops.add_photo(project=id, path=str(data / "tools.png"), paper="a4")
    ops.trace(project=id, photo_id="p1", box=[30, 60, 110, 120], thickness=10)
    wrong = ops.get_project(project=id)["items"][0]
    right = ops.calibrate_photo(project=id, photo_id="p1", paper="letter")["items"][0]
    traced = ops.trace(project=id, photo_id="p1", thickness=10, replace="i1")["items"][0]
    assert abs(wrong["length"] - right["length"]) > 0.5
    assert np.allclose([right["length"], right["width"]], [traced["length"], traced["width"]], atol=0.6)


def test_half_a_bin_is_offered_but_only_a_person_chooses_it():
    id = ops.create_project(name="Bar")["id"]
    ops.add_shape(project=id, name="Bar", shape="rectangle", length=82, width=70, thickness=10)
    offered = ops.choices(project=id)["bins"]
    assert "low-profile-small" not in offered and offered.index("low-profile-large-half") < offered.index("low-profile-large")
    assert ops.arrange(project=id)["bin"] == "low-profile-large"
    for half in ("low-profile-large-half", "organizer-large-half"):  # the pocket touches the least wall beside the seam
        p = ops.update_project(project=id, bin=half)
        assert not errors(ops.arrange(project=id))
