"""From a photo to an outline in millimetres.

A sheet of paper under the object gives a flat reference of known size. Its four
corners fix the scale, remove the tilt, and (with the lens focal length) locate the
camera. Knowing where the camera was matters because an object has height: its upper
edges are closer to the lens and look larger on the paper than they are.
"""
import functools
import json
import os

import cv2
import numpy as np
from PIL import Image, ImageOps
from shapely import affinity
from shapely.geometry import LineString, Polygon

PAPERS = {"letter": (215.9, 279.4), "a4": (210.0, 297.0), "a3": (297.0, 420.0), "a5": (148.0, 210.0)}
PX_PER_MM = 5
MARGIN = 20  # mm of surroundings kept around the sheet in the flattened image
MODEL = "onnx-community/sam2.1-hiera-small-ONNX"
DEFAULT_FOCAL_35 = 26  # main camera of most phones, used when the file has no lens data


def load(source):
    """Returns the upright photo as BGR and the 35 mm equivalent focal length, if recorded."""
    im = Image.open(source)
    focal = im.getexif().get_ifd(0x8769).get(0xA405)
    im = ImageOps.exif_transpose(im).convert("RGB")
    return cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR), (float(focal) if focal else None)


def _largest(shape):
    return max(getattr(shape, "geoms", [shape]), key=lambda g: g.area)


def _order(corners):
    """Clockwise on screen, starting at the corner nearest the top left."""
    c = np.asarray(corners, float)
    mid = c.mean(0)
    c = c[np.argsort(np.arctan2(c[:, 1] - mid[1], c[:, 0] - mid[0]))]
    return np.roll(c, -int(np.argmin(c.sum(1))), axis=0)


def find_paper(img):
    """Corners of the sheet in pixels, or None. White paper is bright and has little colour."""
    k = 1000 / max(img.shape[:2])
    small = cv2.GaussianBlur(cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA), (5, 5), 0)
    lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(float)
    chroma = np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    white = np.clip(lab[..., 0] - 3 * chroma, 0, 255).astype(np.uint8)
    _, mask = cv2.threshold(white, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((7, 7)))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return None
    hull = cv2.convexHull(max(contours, key=cv2.contourArea))
    if cv2.contourArea(hull) < 0.03 * mask.size:
        return None
    quad = _largest_quad(hull[:, 0].astype(float))
    return None if quad is None else _refine(img, _order(quad / k))


def _largest_quad(hull):
    """Four hull vertices spanning the largest area. A sheet's corners are exactly those."""
    pts = cv2.approxPolyDP(hull.astype(np.float32)[:, None], 0.004 * cv2.arcLength(hull.astype(np.float32), True), True)[:, 0].astype(float)
    n = len(pts)
    if n < 4:
        return None
    cross = lambda a, b, c: abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    best, quad = 0, None
    for i in range(n):  # for each diagonal, the best quad takes the farthest point on either side
        for j in range(i + 2, n if i else n - 1):
            one = max(range(i + 1, j), key=lambda m: cross(pts[i], pts[j], pts[m]))
            others = [m % n for m in range(j + 1, n + i)]
            two = max(others, key=lambda m: cross(pts[i], pts[j], pts[m]))
            area = cross(pts[i], pts[j], pts[one]) + cross(pts[i], pts[j], pts[two])
            if area > best:
                best, quad = area, pts[[i, one, j, two]]
    return quad


def _refine(img, quad):
    """Moves each side onto the strongest bright-inside edge nearby and re-intersects the sides."""
    grey = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (0, 0), max(1, max(img.shape) / 1500)).astype(np.float32)
    centre, reach = quad.mean(0), 0.012 * max(img.shape[:2])
    lines = []
    for a, b in zip(quad, np.roll(quad, -1, 0)):
        along = (b - a) / np.linalg.norm(b - a)
        out = np.array([along[1], -along[0]])
        out = out if out @ (a - centre) > 0 else -out
        t = np.linspace(0.04, 0.96, 120)[:, None, None]
        s = np.arange(-reach, reach, 0.5)[None, :, None]
        p = (a + (b - a) * t + out * s).astype(np.float32)
        profile = cv2.remap(grey, p[..., 0], p[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        drop = -np.gradient(profile, axis=1)
        idx = drop.argmax(1)
        ok = drop.max(1) > 0.4 * np.median(drop.max(1))
        pts = p[np.arange(len(p)), idx][ok]
        vx, vy, x, y = cv2.fitLine(pts, cv2.DIST_WELSCH, 0, 0.01, 0.01).ravel()
        lines.append(np.cross([x, y, 1], [x + vx, y + vy, 1]))
    corners = []
    for i in range(4):
        q = np.cross(lines[i - 1], lines[i])
        corners.append(q[:2] / q[2])
    corners = np.array(corners)
    moved = np.linalg.norm(corners - quad, axis=1).max()
    return corners if moved < 4 * reach else quad


def calibrate(shape, corners, paper, focal_35=None):
    """Fixes the sheet's frame (mm, x right, y down) and where the camera was in it."""
    corners = _order(corners)
    side = np.linalg.norm(np.roll(corners, -1, 0) - corners, axis=1)
    w, h = PAPERS[paper]
    if side[0] + side[2] > side[1] + side[3]:
        w, h = h, w
    sheet = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    to_image = cv2.getPerspectiveTransform(sheet, corners.astype(np.float32))
    diag = np.hypot(*shape[:2])
    f = (focal_35 or DEFAULT_FOCAL_35) / 43.27 * diag  # 43.27 mm: diagonal of a 35 mm frame
    K = np.array([[f, 0, shape[1] / 2], [0, f, shape[0] / 2], [0, 0, 1]])
    B = np.linalg.inv(K) @ to_image
    B /= np.sqrt(np.linalg.norm(B[:, 0]) * np.linalg.norm(B[:, 1])) * np.sign(B[2, 2])
    R = np.column_stack([B[:, 0], B[:, 1], np.cross(B[:, 0], B[:, 1])])
    u, _, vt = np.linalg.svd(R)
    camera = -(u @ vt).T @ B[:, 2]
    return {"paper": paper, "corners": corners.round(2).tolist(), "sheet": [w, h],
            "to_image": to_image.tolist(), "camera": [float(camera[0]), float(camera[1]), float(abs(camera[2]))],
            "focal_35": focal_35 or DEFAULT_FOCAL_35, "focal_assumed": focal_35 is None}


def flatten(img, cal):
    """The photo seen from straight above the sheet, at PX_PER_MM, with MARGIN around it."""
    w, h = cal["sheet"]
    to_mm = np.array([[1 / PX_PER_MM, 0, -MARGIN], [0, 1 / PX_PER_MM, -MARGIN], [0, 0, 1]])
    size = (int((w + 2 * MARGIN) * PX_PER_MM), int((h + 2 * MARGIN) * PX_PER_MM))
    return cv2.warpPerspective(img, np.array(cal["to_image"]) @ to_mm, size,
                               flags=cv2.INTER_AREA | cv2.WARP_INVERSE_MAP, borderValue=(128, 128, 128))


@functools.lru_cache(maxsize=4)
def _flattened(file, changed, cal):
    return flatten(cv2.imread(file), json.loads(cal))


def flattened(file, cal):
    """flatten() for a photo on disk. The last few are kept."""
    return _flattened(str(file), file.stat().st_mtime, json.dumps(cal))


def annotated(flat, sheet, outlines):
    """A copy of a flattened photo with the edge of the sheet, a ruler in mm and outlines with their names."""
    img, (width, depth) = flat.copy(), sheet
    px = lambda points: np.round((np.asarray(points) + MARGIN) * PX_PER_MM).astype(np.int32)
    blue, green = (255, 120, 0), (0, 200, 0)
    cv2.polylines(img, [px([(0, 0), (width, 0), (width, depth), (0, depth)])], True, blue, 2)
    marks = [(v, (v, -3)) for v in range(0, int(width) + 1, 20)] + [(v, (-12, v)) for v in range(0, int(depth) + 1, 20)]
    for v, at in marks:
        cv2.putText(img, str(v), px([at])[0].tolist(), 0, 0.6, blue, 2, cv2.LINE_AA)
    for name, seen in outlines.items():
        cv2.polylines(img, [px(seen)], True, green, 2, cv2.LINE_AA)
        cv2.putText(img, name, px(seen).min(0).tolist(), 0, 1, (0, 140, 0), 2, cv2.LINE_AA)
    return img


def shrunk(img, longest):
    k = longest / max(img.shape[:2])
    return cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)


def png(img):
    return cv2.imencode(".png", img)[1].tobytes()


def _paper_relative(flat, sheet):
    """Lab image, plus brightness and colour difference relative to the paper."""
    px = lambda v: int((v + MARGIN) * PX_PER_MM)
    lab = cv2.cvtColor(cv2.GaussianBlur(flat, (0, 0), 1), cv2.COLOR_BGR2LAB).astype(np.float32)
    on = lab[px(3):px(sheet[1] - 3), px(3):px(sheet[0] - 3)].reshape(-1, 3)
    L, a, b = np.median(on[on[:, 0] >= np.percentile(on[:, 0], 60)], 0)
    return lab, lab[..., 0] / L, np.hypot(lab[..., 1] - a, lab[..., 2] - b)


def find_objects(flat, sheet):
    """Rough boxes (sheet mm) around whatever lies on the paper: colour, black, or sharp edges.
    Shadows are grey with soft edges, so they mostly drop out here."""
    lab, light, chroma = _paper_relative(flat, sheet)
    sharp = np.hypot(cv2.Sobel(lab[..., 0], cv2.CV_32F, 1, 0), cv2.Sobel(lab[..., 0], cv2.CV_32F, 0, 1)) > 60
    mask = ((light < 0.4) | (chroma > 20) | sharp).astype(np.uint8)
    edge = int((MARGIN + 3) * PX_PER_MM)
    mask[:edge], mask[-edge:], mask[:, :edge], mask[:, -edge:] = 0, 0, 0, 0
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((4 * PX_PER_MM,) * 2))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((PX_PER_MM,) * 2))
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    return [tuple(float(v) / PX_PER_MM - MARGIN for v in (x, y, x + w, y + h))
            for x, y, w, h, area in stats[1:] if area > 60 * PX_PER_MM ** 2]


@functools.lru_cache(maxsize=1)
def _model():
    """SAM 2.1 (Apache-2.0), fetched once (about 180 MB) and run on the CPU."""
    import onnxruntime as ort
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import LocalEntryNotFoundError

    def file(name):
        try:
            return hf_hub_download(MODEL, name, local_files_only=True)
        except LocalEntryNotFoundError:
            return hf_hub_download(MODEL, name)
    options = ort.SessionOptions()
    options.intra_op_num_threads = min(8, os.cpu_count() or 1)  # more threads wait on each other
    out = []
    for part in ("vision_encoder", "prompt_encoder_mask_decoder"):
        file(f"onnx/{part}.onnx_data")
        out.append(ort.InferenceSession(file(f"onnx/{part}.onnx"), options, providers=["CPUExecutionProvider"]))
    return out


def segment(flat, sheet, box, foreground=(), background=()):
    """Mask of the one object in `box` (sheet mm), and the model's confidence in it, 0 to 1.

    The model expects a box that hugs the object, and people draw loose ones. So it is
    asked twice, with the box as drawn and with the box closed in on what is visible in it,
    and the answer it is surer of wins. `foreground` and `background` are points known to
    be object or not.
    """
    encoder, decoder = _model()
    x0, y0, x1, y1 = box
    side = 1.3 * max(x1 - x0, y1 - y0) + 10  # some surroundings help the model tell object from shadow
    left, top = (x0 + x1 - side) / 2, (y0 + y1 - side) / 2
    k = 1024 / side
    to_crop = lambda p: (np.asarray(p, np.float32).reshape(-1, 2) - [left, top]) * k
    # flat pixel = (mm + MARGIN) * PX_PER_MM; crop pixel = (mm - left) * k
    M = np.array([[k / PX_PER_MM, 0, (-MARGIN - left) * k], [0, k / PX_PER_MM, (-MARGIN - top) * k]])
    crop = cv2.warpAffine(flat, M, (1024, 1024), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    rgb = (crop[..., ::-1] / 255.0 - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
    features = encoder.run(None, {"pixel_values": rgb.transpose(2, 0, 1)[None].astype(np.float32)})
    points = np.concatenate([to_crop(foreground), to_crop(background)])[None, None].astype(np.float32)
    labels = np.array([1] * len(foreground) + [0] * len(background), np.int64).reshape(1, 1, -1)

    def ask(b):
        scores, masks, _ = decoder.run(None, {
            "input_points": points, "input_labels": labels, "input_boxes": to_crop(b).reshape(1, 1, 4).astype(np.float32),
            **{f"image_embeddings.{i}": f for i, f in enumerate(features)}})
        best = scores[0, 0].argmax()
        return float(scores[0, 0, best]), masks[0, 0, best]

    boxes = [box]
    inside = [(max(x0, a), max(y0, b), min(x1, c), min(y1, d)) for a, b, c, d in find_objects(flat, sheet)]
    inside = np.array([b for b in inside if b[0] < b[2] and b[1] < b[3]])
    if len(inside):
        boxes.append((*inside[:, :2].min(0), *inside[:, 2:].max(0)))
    score, logits = max(map(ask, boxes), key=lambda r: r[0])
    logits = cv2.resize(logits, (1024, 1024), interpolation=cv2.INTER_CUBIC)
    back = cv2.warpAffine(logits, M, flat.shape[1::-1], flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=-10)
    return (back > 0).astype(np.uint8), score


def outline(flat, mask):
    """The mask's outer outline in sheet mm, moved onto the sharpest edge close by. Holes are filled."""
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contours = [c for c in contours if len(c) > 20]
    if not contours:
        return None
    ring = _largest(Polygon(max(contours, key=cv2.contourArea)[:, 0]).buffer(1).buffer(-1)).exterior
    # The model places edges to about a millimetre; the photo itself is sharper than that.
    n = int(ring.length / 2)
    pts = np.array([ring.interpolate(i / n, normalized=True).coords[0] for i in range(n)])
    tangent = np.roll(pts, -3, 0) - np.roll(pts, 3, 0)
    normal = np.column_stack([tangent[:, 1], -tangent[:, 0]]) / np.linalg.norm(tangent, axis=1)[:, None]
    s = np.arange(-1.5 * PX_PER_MM, 1.5 * PX_PER_MM + 0.1, 0.25)
    p = (pts[:, None] + normal[:, None] * s[None, :, None]).astype(np.float32)
    lab = cv2.cvtColor(cv2.GaussianBlur(flat, (0, 0), 1), cv2.COLOR_BGR2LAB).astype(np.float32)
    profile = cv2.remap(lab, p[..., 0], p[..., 1], cv2.INTER_LINEAR)
    step = np.linalg.norm(np.gradient(profile, axis=1), axis=2) * np.exp(-0.5 * (s / PX_PER_MM) ** 2)
    shift = s[step.argmax(1)]
    around = np.stack([np.roll(shift, i) for i in range(-7, 8)])  # an edge does not jump about along its length
    shift = np.median(around, 0)
    pts = pts + normal * shift[:, None]
    pts = sum(np.roll(pts, i, 0) * w for i, w in zip(range(-2, 3), (1, 4, 6, 4, 1))) / 16  # pixel steps
    poly = Polygon(pts / PX_PER_MM - MARGIN).buffer(0)
    return _largest(poly).simplify(0.05)


def remove_parallax(seen, camera, thickness, profile):
    """The object's true outline from the outline `seen` against the paper.

    A point at height e appears on the paper scaled away from the spot below the camera by
    H / (H - e), so knowing e is enough to put it back.

    flat: straight sides. Sides facing away from the camera show their top edge and sides
    facing it show their bottom edge; the true outline is the part both readings allow.

    round: a turned body lying down. Its sides show their widest line, at half the
    thickness. An end of radius r shows its upper or lower rim, r above or below that.
    Seen at an angle t across its axis, a circle covers 1 / cos t of its width.
    """
    x, y, H = camera
    if thickness >= H:
        raise ValueError(f"The object is {thickness:g} mm tall but the camera was only {H:.0f} mm up. Check the paper size and thickness.")
    lowered = lambda shape, e: affinity.scale(shape, (H - e) / H, (H - e) / H, origin=(x, y))
    if profile == "flat":
        return _largest(lowered(seen, thickness).intersection(seen))
    mid = thickness / 2
    body = lowered(seen, mid)
    r = np.array(body.minimum_rotated_rectangle.exterior.coords)[:3]
    e = r[1:] - r[:-1]
    axis = e[np.linalg.norm(e, axis=1).argmax()]
    axis /= np.linalg.norm(axis)
    side = np.array([-axis[1], axis[0]])
    pts, foot = np.array(seen.exterior.coords), np.array([x, y])
    for out in (axis, -axis):
        reach = ((pts - foot) @ out).max()  # how far this end appears from the camera's foot
        # Behind the end, past the bulge that its rim makes, the outline is as wide as the end is.
        behind = ((np.array(body.exterior.coords) - foot) @ out).max() - 1 - abs(reach) * mid / H
        base = foot + out * behind
        chord = body.intersection(LineString([base - side * 1000, base + side * 1000])).length
        rim = min(chord / 2, mid)
        end = min(reach * (H - e) / H for e in (mid - rim, mid + rim))
        c = foot + out * end
        body = _largest(body.intersection(Polygon([c + side * 2000, c - side * 2000, c - side * 2000 - out * 4000, c + side * 2000 - out * 4000])))
    centre = np.array(body.minimum_rotated_rectangle.centroid.coords[0])
    cos = (H - mid) / np.hypot(H - mid, (centre - foot) @ side)
    turn = np.degrees(np.arctan2(axis[1], axis[0]))
    upright = affinity.scale(affinity.rotate(body, -turn, origin=tuple(centre)), 1, cos, origin=tuple(centre))
    return affinity.rotate(upright, turn, origin=tuple(centre))


def straighten(poly):
    """Centres the outline and turns its long axis to x. Returns outline, length, width."""
    r = np.array(poly.minimum_rotated_rectangle.exterior.coords)[:3]
    e = r[1:] - r[:-1]
    n = np.linalg.norm(e, axis=1)
    long = e[n.argmax()]
    p = affinity.rotate(poly, -np.degrees(np.arctan2(long[1], long[0])), origin=(0, 0))
    x0, y0, x1, y1 = p.bounds
    p = affinity.translate(p, -(x0 + x1) / 2, -(y0 + y1) / 2)
    return p, x1 - x0, y1 - y0
