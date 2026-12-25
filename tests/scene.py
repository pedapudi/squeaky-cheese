"""Synthetic photos: solids on a sheet of paper seen by a pinhole camera at a known place."""
import cv2
import numpy as np


def camera(position, target, size, focal_35=26):
    """World frame: sheet millimetres, x right, y down, height up. Returns a point projector."""
    f = focal_35 / 43.27 * np.hypot(*size)
    c = np.array(position, float)
    fwd = np.array([*target, 0]) - c
    fwd /= np.linalg.norm(fwd)
    right = np.array([1.0, 0, 0]) - fwd[0] * fwd
    right /= np.linalg.norm(right)
    down = np.cross(right, fwd)  # height makes this frame left-handed
    down *= np.sign(down[1])

    def project(p):
        d = np.atleast_2d(p) - c
        return np.column_stack([d @ right, d @ down]) / (d @ fwd)[:, None] * f + np.array(size) / 2
    return project


def photograph(solids, position, target, size=(1536, 2048), paper=(215.9, 279.4), shadow=0.0, soft=2.5):
    """Each solid is (points (n, 3), BGR colour); solids must be convex. Drawn at 2x and averaged down."""
    big = (size[0] * 2, size[1] * 2)
    proj = camera(position, target, big)
    img = np.full((big[1], big[0], 3), (70, 110, 150), np.uint8)
    poly = lambda pts, col: cv2.fillConvexPoly(img, np.round(cv2.convexHull(proj(pts).astype(np.float32))[:, 0] * 16).astype(np.int32), col, cv2.LINE_AA, 4)
    w, h = paper
    corners = np.array([[0, 0, 0], [w, 0, 0], [w, h, 0], [0, h, 0]], float)
    poly(corners, (236, 238, 238))
    if shadow:
        lit = img.copy()
        for pts, _ in solids:
            poly(np.vstack([pts * [1, 1, 0], pts * [1, 1, 0] + pts[:, 2:] * [[0.9, 0.5, 0]]]), tuple(int(v * (1 - shadow)) for v in (236, 238, 238)))
        img[:] = cv2.GaussianBlur(img, (0, 0), soft * 2 * size[0] / 300) if soft else img  # penumbra of `soft` mm, roughly
        img[:] = np.minimum(img, lit)
    for pts, col in solids:
        poly(pts, col)
    img = cv2.GaussianBlur(cv2.resize(img, size, interpolation=cv2.INTER_AREA), (0, 0), 0.8).astype(np.int16)
    noise = np.random.default_rng(1).normal(0, 3, img.shape).astype(np.int16)
    return np.clip(img + noise, 0, 255).astype(np.uint8), proj(corners) / 2


def bar(cx, cy, length, width, height, angle=0):
    a = np.radians(angle)
    r = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    xy = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]]) * [length / 2, width / 2] @ r + [cx, cy]
    return np.vstack([np.column_stack([xy, np.full(4, z)]) for z in (0, height)])


def lying_cylinder(cx, cy, length, diameter, angle=0):
    t = np.linspace(0, 2 * np.pi, 90)
    y, z = diameter / 2 * np.cos(t), diameter / 2 * (1 + np.sin(t))
    pts = np.vstack([np.column_stack([np.full(90, s * length / 2), y, z]) for s in (-1, 1)])
    a = np.radians(angle)
    r = np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    return np.column_stack([pts[:, :2] @ r + [cx, cy], pts[:, 2]])
