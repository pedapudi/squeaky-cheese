"""Draws the measuring diagrams in docs/ from the container library: python -m squeaky_cheese.measure

Each diagram marks the sizes to take on a real container with a letter and the value the model uses now. A reading that
differs from the printed value shows which entry in bins.json to correct.
"""
from pathlib import Path

from . import kit
from .bins import BINS, bevel_inset, octagon_at

DOCS = Path(__file__).parent.parent / "docs"
INK, PAPER, RED, BLUE, YELLOW, WALL = "#111", "#fffdf5", "#e0281c", "#1546b0", "#f7b500", "#cfd6dd"
MARGIN = 95  # around the container, for its dimension lines


def text(x, y, s, size=17, anchor="middle", colour=INK, weight=400, halo="none"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" fill="{colour}" font-weight="{weight}" stroke="{halo}" stroke-width="7" paint-order="stroke">{s}</text>'


def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{fill}" {extra}/>'


def tag(letter, x, y, value=None, side=1):
    """A letter in a yellow disc, with the value of the model beside it."""
    label = "" if value is None else text(x + side * 24, y + 7, value if isinstance(value, str) else f"{value:g} mm", 19, "start" if side > 0 else "end", BLUE, 700, "#fff")
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="17" fill="{YELLOW}" stroke="{INK}" stroke-width="2.5"/>' + text(x, y + 7, letter, 20, weight=700) + label


def span(x0, y0, x1, y1, inside=False):
    """A dimension line with an arrowhead at each end. For a small gap the arrows point inwards from outside it."""
    if inside:
        dx, dy = ((x1 > x0) * 26, (y1 > y0) * 26)
        return line(x0 - dx, y0 - dy, x0, y0, "e") + line(x1 + dx, y1 + dy, x1, y1, "e")
    return line(x0, y0, x1, y1, "se")


def line(x0, y0, x1, y1, ends=""):
    marks = "".join(f' marker-{name}="url(#a)"' for key, name in (("s", "start"), ("e", "end")) if key in ends)
    return f'<path d="M{x0:.1f} {y0:.1f}L{x1:.1f} {y1:.1f}" stroke="{BLUE}" stroke-width="2.5" fill="none"{marks}/>'


def leader(*points):
    return f'<path d="M{"L".join(f"{x:.1f} {y:.1f}" for x, y in points)}" stroke="{BLUE}" stroke-width="1.5" stroke-dasharray="5 4" fill="none"/>'


def page(width, height, title, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" font-family="Georgia, serif">'
            f'<title>{title}</title><defs><marker id="a" viewBox="0 0 10 10" refX="9.5" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse">'
            f'<path d="M0 0L10 5L0 10z" fill="{BLUE}"/></marker></defs>{rect(0, 0, width, height, PAPER)}'
            f'{rect(2, 2, width - 4, height - 4, "none", f"""stroke="{INK}" stroke-width="4" """)}{text(26, 40, title, 25, "start", weight=700)}{body}</svg>\n')


class Plan:
    """A container seen from above, front at the bottom, at `s` pixels per mm with its centre at (cx, cy)."""

    def __init__(self, tub, cx, cy, s):
        self.tub, self.at, self.s = tub, (lambda x, y: (cx + s * x, cy - s * y)), s

    def box(self, x0, y0, x1, y1, fill, extra=""):
        (a, b), s = self.at(min(x0, x1), max(y0, y1)), self.s
        return rect(a, b, s * abs(x1 - x0), s * abs(y1 - y0), fill, extra)

    def draw(self):
        t, out = self.tub, ""
        for z, fill in ((t["height"], WALL), (0, "#fff")):
            points = " ".join("%.1f,%.1f" % self.at(*p) for p in octagon_at(t, z).exterior.coords)
            out += f'<polygon points="{points}" fill="{fill}" stroke="{INK}" stroke-width="{3 if z else 1.5}"/>'
        for r in t["ribs"]:
            for reach, fill in ((r.get("foot_reach", 0), "#f3aaa4"), (r["reach"], "#8d97a1" if r["kind"] == "housing" else RED)):
                if reach:
                    out += self.box(*self.rib(r, reach), fill, f'stroke="{INK}" stroke-width="1.5"')
        return out + "".join(self.box(b["x"] - b["w"] / 2, b["y"] - b["d"] / 2, b["x"] + b["w"] / 2, b["y"] + b["d"] / 2, "#f3aaa4", f'stroke="{INK}"') for b in t["blocks"])

    def rib(self, r, reach):
        across = r["wall"] in ("front", "back")
        half, sign = self.tub["depth" if across else "width"] / 2, -1 if r["wall"] in ("front", "left") else 1
        u, v = (r["at"] - r["width"] / 2, r["at"] + r["width"] / 2), (sign * half, sign * (half - reach))
        return (u[0], v[0], u[1], v[1]) if across else (v[0], u[0], v[1], u[1])

    def floor(self, side):
        return self.tub[side] - 2 * bevel_inset(self.tub, 0)

    def holders(self, wall, kind="pair"):
        return sorted((r for r in self.tub["ribs"] if r["wall"] == wall and r["kind"] == kind), key=lambda r: r["at"])

    def projection(self, r):
        """How far a holder stands out from the wall beside its top. The model counts from the rim, and the wall leans in below it."""
        return round(r["reach"] - bevel_inset(self.tub, r["top"]), 1)

    def gap(self, wall):
        """The first gap between two holders on a wall: its ends and its size."""
        a, b = self.holders(wall)[:2]
        ends = a["at"] + a["width"] / 2, b["at"] - b["width"] / 2
        return *ends, ends[1] - ends[0]


def drawer(id, title):
    s = 1.75
    tub = BINS[id]["tub"]
    W, H = s * tub["width"] + 2 * MARGIN, s * tub["depth"] + 180
    p = Plan(tub, W / 2, 70 + s * tub["depth"] / 2, s)
    out, w, d = p.draw(), p.floor("width"), p.floor("depth")
    out += span(*p.at(-w / 2, 0), *p.at(w / 2, 0)) + tag("A", *p.at(-60, 0), w)
    x = 85  # clear of the holders and strips in every drawer
    out += span(*p.at(x, -d / 2), *p.at(x, d / 2)) + tag("B", *p.at(x, 90), d)
    a, b, gap = p.gap("front")
    y = -tub["depth"] / 2 + 6
    out += span(*p.at(a, y), *p.at(b, y)) + tag("C", *p.at((a + b) / 2 - 16, y + 16), gap)
    a, b, gap = p.gap("right")
    x = tub["width"] / 2 - 6
    out += span(*p.at(x, a), *p.at(x, b)) + tag("D", *p.at(x - 14, 24), gap, -1)
    r = p.holders("back")[0]
    y = tub["depth"] / 2 - 6
    out += span(*p.at(r["at"] - r["width"] / 2, y), *p.at(r["at"] + r["width"] / 2, y), inside=True) + tag("E", *p.at(r["at"] - 32, y - 2), r["width"], -1)
    for letter, r, sign in (("F", p.holders("right")[0], 1), ("G", p.holders("left", "housing")[0], -1)):
        x, y = sign * tub["width"] / 2, r["at"] - (r["width"] / 2 + 6 if letter == "F" else 8)
        face = x - sign * r["reach"]
        out += span(*p.at(min(x, face), y), *p.at(max(x, face), y), inside=True) + leader(p.at(face, y), p.at(face - sign * 30, y))
        if letter == "F":
            out += leader(p.at(face, y), p.at(face, r["at"]))
        out += tag(letter, *p.at(face - sign * 32, y), p.projection(r), -sign)
    strips = tub["blocks"]
    x, y = p.at(-124, 74)
    out += tag("H", x, y) + text(x, y - 46, "strips on the floor?", 18, colour=BLUE) + text(x, y - 26, f"{strips[0]['top']:g} mm tall in the model" if strips else "none in the model", 18, colour=BLUE)
    low = f" Pink: low parts, up to {strips[0]['top']:g} mm tall." if strips else ""
    return page(W, H, title, out + text(W / 2, H - 72, "Front of the drawer (handle)", 18) + text(W / 2, H - 30, f"Red: separator holders. Grey: housings of the drawer slides.{low}", 17))


def deep(title):
    s = 1.6
    front, back = BINS["deep-organizer-front"]["tub"], BINS["deep-organizer-back"]["tub"]
    wall, inside = 304.8 - front["depth"] - back["depth"], 304.8  # what the two sections leave of the 12 in inside depth is the fixed wall
    W, H = s * front["width"] + 2 * MARGIN, s * inside + 2 * MARGIN
    top = MARGIN - 10
    pb = Plan(back, W / 2, top + s * back["depth"] / 2, s)
    pf = Plan(front, W / 2, top + s * (back["depth"] + wall + front["depth"] / 2), s)
    out = rect(W / 2 - s * front["width"] / 2 - 8, top - 8, s * front["width"] + 16, s * inside + 16, INK, 'rx="26"') + pb.draw() + pf.draw()
    x = -84
    for p, letter in ((pf, "J"), (pb, "K")):
        d = p.floor("depth")
        out += span(*p.at(x, -d / 2), *p.at(x, d / 2)) + tag(letter, *p.at(x, 0), d)
    a, b, gap = pf.gap("back")
    y = front["depth"] / 2 - 24
    a, b = -b, -a  # the gap on the right of the centre
    out += span(*pf.at(a, y), *pf.at(b, y)) + leader(pf.at(a, y), pf.at(a, y + 24)) + leader(pf.at(b, y), pf.at(b, y + 24)) + tag("L", *pf.at((a + b) / 2 - 12, y - 14), gap)
    r = pf.holders("front")[-1]
    x, y = r["at"] + 14, -front["depth"] / 2
    out += span(*pf.at(x, y), *pf.at(x, y + r["reach"])) + leader(pf.at(x, y + 7), pf.at(x - 20, y + 34)) + tag("M", *pf.at(x - 24, y + 38), pf.projection(r), -1)
    out += text(W / 2, H - 64, "Front of the organizer (latches)", 18) + text(W / 2, H - 28, "The black band across the middle is the fixed wall. Measure J and K between the walls, at the floor.", 17)
    return page(W, H, title, out)


def small(title):
    t, s = BINS["low-profile-small"]["tub"], 4.0
    r = next(r for r in t["ribs"] if r["wall"] == "front")
    gap = 90
    W, H = 2 * s * t["width"] + gap + 2 * MARGIN, s * t["width"] + 180
    p = Plan(t, MARGIN + s * t["width"] / 2, 80 + s * t["width"] / 2, s)
    out, half = p.draw(), t["width"] / 2
    out += span(*p.at(-half, 22), *p.at(half, 22)) + tag("N", *p.at(-10, 22), t["width"])
    out += text(p.at(0, 0)[0], p.at(0, -half)[1] + 34, "From above", 18)
    # The bin cut through the middle: the side holders stand against the walls, and their feet run down the bevel.
    ox, oy = MARGIN + s * t["width"] + gap + s * half, 120 + s * 62
    at = lambda x, z: (ox + s * x, oy - s * z)
    path = lambda points, fill: f'<polygon points="{" ".join("%.1f,%.1f" % at(*q) for q in points)}" fill="{fill}" stroke="{INK}" stroke-width="2"/>'
    f, h, b = half - t["bevel_run"], t["height"], t["bevel_rise"]
    inner = [(-half, h), (-half, b), (-f, 0), (f, 0), (half, b), (half, h)]
    out += path([(-half - 2.5, h), *inner, (half + 2.5, h), (half + 2.5, -2.5), (-half - 2.5, -2.5)], WALL)
    for sign in (-1, 1):
        out += path([(sign * x, z) for x, z in ((half, r["top"]), (half - r["reach"], r["top"]), (half - r["reach"], b), (half - r["foot_reach"], b), (half - r["foot_reach"], 0), (f, 0), (half, b))], RED)
    lid = h + 4
    out += rect(*at(-half - 5, lid + 3), s * (2 * half + 10), 3 * s, "#8d97a1", f'stroke="{INK}" stroke-width="2"') + text(*at(0, lid + 6), "closed lid", 17)
    out += span(*at(26, 0), *at(26, lid)) + tag("R", *at(26, 18), f"{t['insert_height']:g} mm or more", -1)
    for letter, z, reach in (("P", 30, r["reach"]), ("Q", 6, r["foot_reach"])):
        out += span(*at(reach - half, z), *at(half - reach, z)) + tag(letter, *at(-20, z), t["width"] - 2 * reach)
    out += text(at(0, 0)[0], at(0, -2.5)[1] + 34, "Cut through the middle, from the side", 18)
    return page(W, H, title, out)


def caliper(x, y, length, reading):
    """Calipers standing on their end, with the depth rod reaching `reading` pixels below the end of the beam."""
    ticks = "".join(f'<path d="M{x - 24:.1f} {y - 14 - 10 * n:.1f}h{16 if n % 5 == 0 else 9}" stroke="{INK}" stroke-width="1.5"/>' for n in range(int(length / 10) - 4))
    return rect(x + 14, y - 40, 7, 40 + reading, "#8d97a1", f'stroke="{INK}" stroke-width="1.5"') + rect(x - 26, y - length, 52, length, WALL, f'stroke="{INK}" stroke-width="2.5"') + ticks


def methods(title):
    W, H, third = 1080, 440, 360
    out = "".join(f'<path d="M{third * n} 66V{H - 20}" stroke="{INK}" stroke-width="2"/>' for n in (1, 2))
    # A gap between two holders, with the jaws for inside sizes.
    out += text(180, 92, "Gap: C, D, L, N, P, Q", 21, weight=700) + rect(30, 330, 300, 26, WALL, f'stroke="{INK}" stroke-width="2"')
    out += "".join(rect(x, 270, 30, 60, RED, f'stroke="{INK}" stroke-width="2"') for x in (50, 280))
    out += rect(60, 150, 260, 34, WALL, f'stroke="{INK}" stroke-width="2.5"')
    out += "".join(f'<path d="M{x} 184v112h{w}v-112z" fill="{WALL}" stroke="{INK}" stroke-width="2.5"/>' for x, w in ((80, 15), (280, -15)))
    out += span(80, 312, 280, 312)
    out += text(180, 384, "Push the small jaws apart until they touch", 17) + text(180, 406, "both holders, or both walls for N.", 17)
    # A projection, with the depth rod.
    out += text(540, 92, "Projection: F, G, M", 21, weight=700) + rect(400, 330, 280, 26, WALL, f'stroke="{INK}" stroke-width="2"')
    out += rect(462, 280, 64, 50, RED, f'stroke="{INK}" stroke-width="2"') + caliper(520, 280, 170, 50)
    out += span(580, 280, 580, 330) + leader((528, 280), (590, 280))
    out += text(540, 384, "Near the top of the holder, rest the end", 17) + text(540, 406, "on it and slide the thin rod to the wall.", 17)
    # Height under the lid, with a ball of clay.
    out += text(900, 92, "Height under the lid: R", 21, weight=700) + rect(770, 330, 260, 26, WALL, f'stroke="{INK}" stroke-width="2"')
    out += rect(770, 180, 260, 20, "#8d97a1", f'stroke="{INK}" stroke-width="2"') + f'<path d="M868 330q-22 -70 -8 -130h80q14 60 -8 130z" fill="{YELLOW}" stroke="{INK}" stroke-width="2.5"/>'
    out += span(985, 200, 985, 330) + text(900, 272, "clay", 18) + text(900, 170, "closed lid", 17)
    out += text(900, 384, "Close the lid on a tall lump of soft clay.", 17) + text(900, 406, "Open it and measure the clay.", 17)
    return page(W, H, title, out)


def outline(solid, z, at, fill):
    """The cut through a solid at height z, drawn with its holes open."""
    path = "".join("M" + "L".join("%.1f %.1f" % at(*p) for p in ring) + "Z" for ring in solid.slice(z).to_polygons())
    return f'<path d="{path}" fill="{fill}" fill-rule="evenodd" stroke="{INK}" stroke-width="1.2"/>'


def reading(title):
    """A stick between two holders, set to a size that shows how the vernier is read."""
    s, length, size, W, H = 9.4, 62, 88.6, 1080, 650
    at = lambda x, y: (125 + s * x, 385 - s * y)
    out = "".join(rect(x, 136, 60, 275, RED, f'stroke="{INK}" stroke-width="2"') for x in (at(0, 0)[0] - 60, at(size, 0)[0]))
    lower, upper = kit.bars(length, size)
    for bar, fill in ((upper, "#fff"), (lower, WALL)):  # the lower bar last, because it covers the ridge of the upper one
        out += outline(bar, 2, at, INK) + outline(bar, kit.THICK - kit.DEEP / 2, at, fill)
    lines, marks = dict(kit.lines(length, size)), dict(kit.marks(length))
    below = max(n for n, x in marks.items() if x <= lines[0])
    step = min(lines, key=lambda k: min(abs(lines[k] - x) for x in marks.values()))
    for letter, x, y, foot, way in (("1", marks[below], kit.BAR - 3, 455, -1), ("2", lines[step], kit.BAR + 3.2, 85, 1)):
        px, py = at(x, y)
        out += line(px, foot + way * 20, px, py, "e") + tag(letter, px, foot)
    y = 525
    for row in (f"1. The mark just left of the 0 on the upper bar: {below}. The marks are 2 mm apart, and every fifth one is long.",
                f"2. The upper line that meets a mark below it best: line {step} after the 0. Each line counts 0.2 mm, which makes {step * 0.2:.1f}.",
                f"The sum is the size: {below} + {step * 0.2:.1f} = {below + step * 0.2:.1f} mm."):
        out += text(60, y, row, 19, "start")
        y += 40
    return page(W, H, title, out)


def drawings():
    return {"measure-drawer": drawer("drawer-3", "Drawer of the 3-drawer box, from above"),
            "measure-drawer-4": drawer("drawer-4", "Drawer of the 4-drawer box, from above"),
            "measure-deep-organizer": deep("Deep organizer, from above"),
            "measure-small-bin": small("Small bin of the low-profile organizer"),
            "measure-calipers": methods("How to take the readings"),
            "measure-stick": reading("How to read a printed measuring stick")}


def main():
    for name, svg in drawings().items():
        (DOCS / f"{name}.svg").write_text(svg)


if __name__ == "__main__":
    main()
