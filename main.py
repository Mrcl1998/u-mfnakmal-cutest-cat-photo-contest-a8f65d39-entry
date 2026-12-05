#!/usr/bin/env python3
"""Cutest Cat Photo Contest — peekaboo ginger kitten illustration.

Pure stdlib. Draws a 1024x1024 picture of a tiny ginger kitten peeking
over a soft knitted blanket on a sunny windowsill, with a red yarn ball,
and writes it to /output/entry.png (or $MAKEFUN_OUTPUT_DIR/entry.png).

Deterministic: no network, no clock, no randomness. Own rasterizer and
own PNG encoder.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.pix = bytearray(w * h * 3)

    def set(self, x, y, rgb):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.pix[i] = rgb[0]
            self.pix[i + 1] = rgb[1]
            self.pix[i + 2] = rgb[2]

    def blend(self, x, y, rgb, a):
        """Blend rgb over the pixel at (x, y) with alpha a in [0, 1]."""
        if a <= 0.0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        if a >= 1.0:
            self.set(x, y, rgb)
            return
        i = (y * self.w + x) * 3
        b = 1.0 - a
        self.pix[i] = int(rgb[0] * a + self.pix[i] * b + 0.5)
        self.pix[i + 1] = int(rgb[1] * a + self.pix[i + 1] * b + 0.5)
        self.pix[i + 2] = int(rgb[2] * a + self.pix[i + 2] * b + 0.5)

    def get(self, x, y):
        i = (y * self.w + x) * 3
        return (self.pix[i], self.pix[i + 1], self.pix[i + 2])


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return (int(lerp(c1[0], c2[0], t) + 0.5),
            int(lerp(c1[1], c2[1], t) + 0.5),
            int(lerp(c1[2], c2[2], t) + 0.5))


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


# ---------------------------------------------------------------- shapes
def hline(c, x0, x1, y, rgb, a=1.0):
    if y < 0 or y >= c.h:
        return
    x0 = max(0, int(x0))
    x1 = min(c.w - 1, int(x1))
    if a >= 1.0:
        i = (y * c.w + x0) * 3
        for x in range(x0, x1 + 1):
            c.pix[i] = rgb[0]
            c.pix[i + 1] = rgb[1]
            c.pix[i + 2] = rgb[2]
            i += 3
    else:
        for x in range(x0, x1 + 1):
            c.blend(x, y, rgb, a)


def circle(c, cx, cy, r, rgb, a=1.0):
    r2 = r * r
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(c.h - 1, int(math.ceil(cy + r)))
    for y in range(y0, y1 + 1):
        dy = y - cy
        dx = math.sqrt(max(0.0, r2 - dy * dy))
        hline(c, cx - dx, cx + dx, y, rgb, a)


def ellipse(c, cx, cy, rx, ry, rgb, a=1.0, rot=0.0):
    """Filled ellipse, optionally rotated by rot radians."""
    co = math.cos(rot)
    si = math.sin(rot)
    y0 = max(0, int(math.floor(cy - max(rx, ry) - 1)))
    y1 = min(c.h - 1, int(math.ceil(cy + max(rx, ry) + 1)))
    x0 = max(0, int(math.floor(cx - max(rx, ry) - 1)))
    x1 = min(c.w - 1, int(math.ceil(cx + max(rx, ry) + 1)))
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            dx = x - cx
            dy = y - cy
            # rotate point back by -rot
            u = dx * co + dy * si
            v = -dx * si + dy * co
            if (u / rx) ** 2 + (v / ry) ** 2 <= 1.0:
                c.blend(x, y, rgb, a)


def poly(c, pts, rgb, a=1.0):
    """Filled polygon (scanline)."""
    if len(pts) < 3:
        return
    ys = [p[1] for p in pts]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(c.h - 1, int(math.ceil(max(ys))))
    n = len(pts)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                t = (y - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            hline(c, xs[k], xs[k + 1], y, rgb, a)


def rrect(c, x0, y0, x1, y1, r, rgb, a=1.0):
    r = min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    # body
    for y in range(max(0, int(y0)), min(c.h, int(y1) + 1)):
        hline(c, x0, x1, y, rgb, a)
    # cut the corners back: redraw corner squares with background is not
    # possible, so instead clip by drawing circles at the corners and
    # relying on the caller to draw rrect on a clean area; simpler: fill
    # the four corner circles with the same colour and then erase the
    # corner squares outside the arc using a mask colour passed by caller.
    # (Not used for precise corners here; corners are softened by arcs.)
    for (cx, cy) in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                     (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circle(c, cx, cy, r, rgb, a)


def thick_line(c, x0, y0, x1, y1, rgb, w, a=1.0):
    dx = x1 - x0
    dy = y1 - y0
    dist = math.hypot(dx, dy)
    steps = max(1, int(dist * 2))
    r = w / 2.0
    for i in range(steps + 1):
        t = i / steps
        circle(c, x0 + dx * t, y0 + dy * t, r, rgb, a)


def arc(c, cx, cy, r, a0, a1, rgb, w, a=1.0):
    steps = max(8, int(abs(a1 - a0) * r))
    px = None
    py = None
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        x = cx + r * math.cos(t)
        y = cy + r * math.sin(t)
        if px is not None:
            thick_line(c, px, py, x, y, rgb, w, a)
        px, py = x, y


def soft_circle(c, cx, cy, r, rgb, a_max):
    """Circle with a soft radial falloff edge."""
    y0 = max(0, int(math.floor(cy - r)))
    y1 = min(c.h - 1, int(math.ceil(cy + r)))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / r
        for x in range(max(0, int(cx - r)), min(c.w - 1, int(cx + r) + 1)):
            dx = (x - cx) / r
            d = math.sqrt(dx * dx + dy * dy)
            if d < 1.0:
                fall = 1.0 - d * d
                c.blend(x, y, rgb, a_max * fall)


# ---------------------------------------------------------------- PNG
def _chunk(tag, data):
    out = struct.pack(">I", len(data)) + tag + data
    out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return out


def write_png(c, path):
    raw = bytearray()
    stride = c.w * 3
    for y in range(c.h):
        raw.append(0)  # filter: none
        raw += c.pix[y * stride:(y + 1) * stride]
    ihdr = struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n"
    png += _chunk(b"IHDR", ihdr)
    png += _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


# ---------------------------------------------------------------- palette
WALL_TOP = (250, 232, 203)
WALL_BOT = (244, 214, 176)
SILL_TOP = (226, 178, 118)
SILL_BOT = (198, 142, 82)
BLANKET = (250, 240, 224)
BLANKET_SHADE = (238, 220, 196)
BLANKET_STRIPE = (224, 148, 138)
KNIT = (214, 190, 164)
FUR = (242, 166, 90)
FUR_LIGHT = (250, 199, 138)
FUR_DARK = (214, 128, 58)
FUR_PALE = (253, 224, 180)
EAR_INNER = (244, 160, 150)
EYE_AMBER = (176, 110, 32)
EYE_DARK = (58, 34, 16)
NOSE = (226, 110, 118)
MOUTH = (120, 70, 50)
YARN = (214, 74, 74)
YARN_DARK = (178, 52, 52)
WHITE = (255, 255, 255)
CREAM = (255, 250, 240)


def draw_scene(c):
    # ---- warm wall, vertical gradient + soft sun glow upper-left
    for y in range(H):
        t = y / (H - 1)
        col = mix(WALL_TOP, WALL_BOT, t)
        hline(c, 0, W - 1, y, col)
    soft_circle(c, 210, 150, 420, (255, 246, 214), 0.35)
    soft_circle(c, 880, 120, 300, (255, 240, 200), 0.22)
    # sunbeam diagonal
    poly(c, [(60, 0), (330, 0), (760, 700), (430, 700)],
         (255, 248, 222), 0.10)
    poly(c, [(420, 0), (560, 0), (900, 700), (720, 700)],
         (255, 248, 222), 0.07)
    # soft bokeh dots in the light
    for (bx, by, br, ba) in ((180, 240, 26, 0.20), (300, 130, 16, 0.18),
                             (820, 300, 20, 0.16), (700, 180, 12, 0.18),
                             (120, 420, 14, 0.12), (900, 430, 15, 0.12)):
        soft_circle(c, bx, by, br, (255, 252, 235), ba)

    # ---- windowsill band
    for y in range(700, 800):
        t = (y - 700) / 99.0
        hline(c, 0, W - 1, y, mix(SILL_TOP, SILL_BOT, t))
    hline(c, 0, W - 1, 700, (240, 200, 148))
    hline(c, 0, W - 1, 701, (240, 200, 148))
    # soft shadow under the sill lip
    for y in range(800, 824):
        a = 0.14 * (1.0 - (y - 800) / 24.0)
        hline(c, 0, W - 1, y, (120, 70, 40), a)

    # ---- blanket: big draped shape over the sill, lower half
    # main body
    poly(c, [(60, 1024), (60, 760), (150, 700), (874, 700), (964, 760),
             (964, 1024)], BLANKET)
    # rounded top edge of the blanket (the fold the kitten peeks over):
    # a soft roll that merges into the blanket body below it
    for x in range(150, 875):
        t = (x - 150) / 724.0
        edge = 694 - 22 * math.sin(math.pi * clamp(t, 0.0, 1.0)) ** 1.2
        circle(c, x, edge, 17, BLANKET)
    # fold shadow just under the roll
    for x in range(150, 875):
        t = (x - 150) / 724.0
        edge = 694 - 22 * math.sin(math.pi * clamp(t, 0.0, 1.0)) ** 1.2
        for dy in range(0, 12):
            a = 0.12 * (1.0 - dy / 12.0)
            c.blend(x, int(edge) + 16 + dy, (150, 110, 80), a)
    # dusty-rose stripes
    for (sx, sw) in ((250, 34), (740, 34)):
        poly(c, [(sx, 1024), (sx, 730), (sx + sw, 730), (sx + sw, 1024)],
             BLANKET_STRIPE, 0.85)
    # knit texture: rows of little V stitches
    for row in range(760, 1010, 34):
        for x in range(90, 940, 30):
            off = 15 if (row // 34) % 2 else 0
            xx = x + off
            if xx > 940:
                continue
            thick_line(c, xx - 7, row, xx, row + 12, KNIT, 3, 0.55)
            thick_line(c, xx + 7, row, xx, row + 12, KNIT, 3, 0.55)

    # ---- yarn ball on the sill, right side, with a loose thread
    circle(c, 838, 636, 62, YARN)
    circle(c, 838, 636, 62, YARN_DARK, 0.0)
    # yarn wrap arcs
    arc(c, 838, 636, 52, 0.5, 2.4, YARN_DARK, 5, 0.8)
    arc(c, 838, 636, 40, 2.6, 4.6, YARN_DARK, 5, 0.8)
    arc(c, 838, 636, 28, 4.9, 6.4, YARN_DARK, 5, 0.8)
    arc(c, 838, 636, 58, 3.4, 5.2, (240, 110, 110), 4, 0.7)
    # highlight
    soft_circle(c, 816, 612, 26, (255, 170, 160), 0.55)
    # loose thread lying on the sill, curling gently toward the kitten
    for (ax, ay, bx, by) in ((800, 668, 762, 686), (762, 686, 724, 682),
                             (724, 682, 694, 700), (694, 700, 668, 706)):
        thick_line(c, ax, ay, bx, by, YARN_DARK, 4, 0.9)

    # ---- kitten head (peeking over the blanket)
    cx, cy = 512, 500
    # ears (behind head)
    # left ear upright, slightly tilted, poking clear of the head
    poly(c, [(cx - 200, cy - 92), (cx - 122, cy - 190), (cx - 54, cy - 66)],
         FUR)
    poly(c, [(cx - 172, cy - 96), (cx - 124, cy - 150), (cx - 82, cy - 76)],
         EAR_INNER)
    # right ear flopped outward
    ellipse(c, cx + 168, cy - 128, 66, 40, FUR, 1.0, rot=0.85)
    ellipse(c, cx + 168, cy - 122, 40, 22, EAR_INNER, 1.0, rot=0.85)
    # head
    ellipse(c, cx, cy, 215, 200, FUR)
    # face patches: pale muzzle + forehead blaze
    ellipse(c, cx, cy + 78, 118, 82, FUR_PALE)
    ellipse(c, cx, cy - 108, 66, 52, FUR_LIGHT)
    # forehead stripes
    for (sx, sy, ex, ey) in ((cx - 78, cy - 150, cx - 66, cy - 96),
                             (cx - 22, cy - 168, cx - 18, cy - 108),
                             (cx + 34, cy - 166, cx + 30, cy - 106),
                             (cx + 86, cy - 146, cx + 74, cy - 94)):
        thick_line(c, sx, sy, ex, ey, FUR_DARK, 13, 0.75)
    # cheek stripes
    for (sx, sy, ex, ey) in ((cx - 196, cy - 20, cx - 152, cy - 6),
                             (cx - 198, cy + 22, cx - 156, cy + 30),
                             (cx + 196, cy - 20, cx + 152, cy - 6),
                             (cx + 198, cy + 22, cx + 156, cy + 30)):
        thick_line(c, sx, sy, ex, ey, FUR_DARK, 10, 0.55)

    # ---- eyes: big, round, glossy — the cute centre of the picture
    for (ex, ey) in ((cx - 88, cy - 18), (cx + 88, cy - 18)):
        circle(c, ex, ey, 66, WHITE)
        circle(c, ex, ey, 51, EYE_AMBER)
        circle(c, ex, ey, 32, EYE_DARK)
        # iris ring detail
        arc(c, ex, ey, 40, 0.3, 2.8, (120, 70, 20), 4, 0.6)
        # big glossy highlights
        circle(c, ex - 16, ey - 20, 15, WHITE)
        circle(c, ex + 14, ey + 12, 7, WHITE, 0.9)
    # tiny pink eye-corner blush
    soft_circle(c, cx - 168, cy + 34, 22, (244, 150, 140), 0.35)
    soft_circle(c, cx + 168, cy + 34, 22, (244, 150, 140), 0.35)

    # ---- nose, mouth, whiskers
    poly(c, [(cx - 26, cy + 62), (cx + 26, cy + 62), (cx, cy + 92)], NOSE)
    circle(c, cx - 12, cy + 66, 6, (240, 140, 145))
    circle(c, cx + 12, cy + 66, 6, (240, 140, 145))
    # mouth: little "w"
    arc(c, cx - 16, cy + 92, 16, 0.15, 2.6, MOUTH, 4, 0.9)
    arc(c, cx + 16, cy + 92, 16, 0.55, 3.0, MOUTH, 4, 0.9)
    # whiskers
    for (sx, sy, ex, ey) in ((cx - 128, cy + 66, cx - 252, cy + 44),
                             (cx - 128, cy + 84, cx - 250, cy + 92),
                             (cx - 124, cy + 100, cx - 240, cy + 132),
                             (cx + 128, cy + 66, cx + 252, cy + 44),
                             (cx + 128, cy + 84, cx + 250, cy + 92),
                             (cx + 124, cy + 100, cx + 240, cy + 132)):
        thick_line(c, sx, sy, ex, ey, (255, 250, 240), 3, 0.85)

    # ---- little paws gripping the blanket edge
    for (px, py) in ((cx - 138, 716), (cx + 138, 716)):
        ellipse(c, px, py, 52, 34, FUR)
        ellipse(c, px, py + 6, 34, 20, FUR_PALE)
        # toe lines
        thick_line(c, px - 16, py - 12, px - 16, py + 10, FUR_DARK, 3, 0.6)
        thick_line(c, px + 2, py - 14, px + 2, py + 12, FUR_DARK, 3, 0.6)
        thick_line(c, px + 20, py - 12, px + 20, py + 10, FUR_DARK, 3, 0.6)
    # soft shadow of the head on the blanket
    for x in range(cx - 200, cx + 201):
        t = (x - (cx - 200)) / 400.0
        sh = 18 * math.sin(math.pi * clamp(t, 0.0, 1.0)) ** 1.2
        for dy in range(0, int(sh) + 1):
            a = 0.10 * (1.0 - dy / max(1.0, sh))
            c.blend(x, 726 + dy, (150, 110, 80), a)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    c = Canvas(W, H)
    draw_scene(c)
    path = os.path.join(out_dir, "entry.png")
    size = write_png(c, path)
    print("wrote %s (%d bytes, %dx%d)" % (path, size, W, H))


if __name__ == "__main__":
    main()
