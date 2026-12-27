"""The plan of an insert as a picture, for agents and thumbnails, with a grid in millimetres. y points up."""
import cv2
import numpy as np
from shapely.geometry import box
from shapely.ops import unary_union

from .blank import pieces
from .check import faults
from .insert import tiers
from .limits import GRAIN

EDGE = 12  # mm around the container, for the numbers of the grid
OUTSIDE, HOLDERS, TOP, LABEL, POST = (250,) * 3, (190, 190, 235), (225,) * 3, (255,) * 3, (170,) * 3  # colours are blue, green, red
GOOD, BAD = (30, 120, 30), (40, 40, 220)


class Canvas:
    """A picture that is drawn on in bin coordinates."""

    def __init__(self, width, depth):
        self.scale = min(9, 1400 / max(width, depth))
        self.middle = np.array([width / 2 + EDGE, depth / 2 + EDGE])
        x, y = (int(2 * v * self.scale) for v in self.middle)
        self.image = np.full((y, x, 3), OUTSIDE[0], np.uint8)

    def at(self, points):
        return np.round((np.asarray(points) * [1, -1] + self.middle) * self.scale).astype(np.int32)

    def fill(self, shape, colour):
        cv2.fillPoly(self.image, [self.at(g.exterior.coords) for g in pieces(shape)], colour)

    def line(self, shape, colour, thick=1):
        cv2.polylines(self.image, [self.at(g.exterior.coords) for g in pieces(shape)], True, colour, thick, cv2.LINE_AA)

    def text(self, words, x, y, colour, size=0.4):
        cv2.putText(self.image, words, self.at([(x, y)])[0].tolist(), 0, size, colour, 1, cv2.LINE_AA)

    def grid(self, width, depth):
        """Lines every 10 mm."""
        for v in range(-10 * int(width // 20), int(width / 2) + 1, 10):
            cv2.line(self.image, *self.at([(v, -depth / 2 - 3), (v, depth / 2)]).tolist(), (205,) * 3 if v else (150,) * 3, 1)
            self.text(str(v), v - 2, -depth / 2 - 8, (110,) * 3)
        for v in range(-10 * int(depth // 20), int(depth / 2) + 1, 10):
            cv2.line(self.image, *self.at([(-width / 2 - 3, v), (width / 2, v)]).tolist(), (205,) * 3 if v else (150,) * 3, 1)
            self.text(str(v), -width / 2 - 10, v - 1, (110,) * 3)


def plan(project):
    """The plan as a PNG file. The upper one of two tiers is drawn above the lower one."""
    bad = {i["item"] for i in faults(project)}
    views = [(insert.name, _tier(insert, bad)) for insert in reversed(tiers(project))]
    if len(views) > 1:
        wide = max(v.shape[1] for _, v in views)
        views = [(name, cv2.copyMakeBorder(v, 30, 0, 0, wide - v.shape[1], cv2.BORDER_CONSTANT, value=OUTSIDE)) for name, v in views]
        for name, v in views:
            cv2.putText(v, f"{name.capitalize()} tier", (12, 24), 0, 0.8, (40,) * 3, 2, cv2.LINE_AA)
    return cv2.imencode(".png", np.vstack([v for _, v in views]))[1].tobytes()


def _tier(insert, bad):
    container, height = insert.blank.container, insert.height
    c, rim = Canvas(container.width, container.depth), container.outline(height)
    top = [part.region(height - GRAIN, 0.0, height).shape for part in insert.parts]
    c.fill(rim, HOLDERS)
    c.fill(unary_union(top), TOP)
    for shape, z in sorted(insert.cuts, key=lambda cut: -cut[1]):  # the deeper, the darker
        c.fill(shape, (int(200 - 150 * (height - z) / height),) * 3)
    for bounds in insert.labels:
        c.fill(box(*bounds), LABEL)
    if insert.blank.seat is not None:
        for post in insert.blank.post_outlines:
            c.fill(post, POST)
    for notch in (n for pair in insert.notches for n in pair):
        c.fill(notch.shape.intersection(rim), OUTSIDE)
        c.line(notch.shape.intersection(rim), (90,) * 3)
    c.grid(container.width, container.depth)
    for part in insert.parts:
        c.line(part.region(0.0, 0.0, height).shape, (170, 120, 60))
    for item, pocket in zip(insert.items, insert.pockets):
        c.line(pocket, BAD if item.id in bad else GOOD, 2)
        c.text(f"{item.id} {item.name} d{item.depth:g}", item.x - 10, item.y, (255,) * 3, 0.5)
    return c.image
