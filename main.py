#!/usr/bin/env python3
"""Tiny Robot Coffee Buddy — a cozy little robot holding a cup of coffee.

Draws the picture pixel by pixel with a small software renderer written
only on the Python standard library (no PIL in the grading sandbox),
then writes it to /output/entry.png as a 1024x1024 PNG.

The scene: a round cream robot with a dark face screen, big glossy eyes
and rosy cheeks, hugging a steaming cup of coffee with both hands,
standing on a warm cafe counter under two hanging lamps.
"""

import math
import os
import struct
import zlib

# ---------------------------------------------------------------- canvas
LOGICAL = 1024          # the picture is 1024 x 1024
SS = 2                  # supersampling factor for anti-aliasing
W = LOGICAL * SS
H = LOGICAL * SS

buf = bytearray(W * H * 3)


def _idx(x, y):
    return (y * W + x) * 3


def blend_px(x, y, color, alpha):
    """Blend color over the pixel at device coords (x, y); alpha 0..255."""
    if alpha <= 0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    i = _idx(x, y)
    if alpha >= 255:
        buf[i] = color[0]
        buf[i + 1] = color[1]
        buf[i + 2] = color[2]
    else:
        inv = 255 - alpha
        buf[i] = (color[0] * alpha + buf[i] * inv) // 255
        buf[i + 1] = (color[1] * alpha + buf[i + 1] * inv) // 255
        buf[i + 2] = (color[2] * alpha + buf[i + 2] * inv) // 255


def fill_background(top, bottom):
    """Vertical gradient over the whole canvas (logical colours)."""
    rowlen = W * 3
    for y in range(H):
        t = y / (H - 1)
        r = int(top[0] + (bottom[0] - top[0]) * t)
        g = int(top[1] + (bottom[1] - top[1]) * t)
        b = int(top[2] + (bottom[2] - top[2]) * t)
        start = y * rowlen
        buf[start:start + rowlen] = bytes((r, g, b)) * W


def rect(x, y, w, h, color):
    """Solid axis-aligned rectangle in logical units (fast path)."""
    x, y, w, h = int(x * SS), int(y * SS), int(w * SS), int(h * SS)
    rowlen = w * 3
    rowbytes = bytes(color) * w
    for yy in range(max(0, y), min(H, y + h)):
        start = (yy * W + x) * 3
        buf[start:start + rowlen] = rowbytes


def _aa(dist_inside):
    """Coverage 0..255 from a signed distance (positive = inside)."""
    c = dist_inside + 0.5
    if c <= 0.0:
        return 0
    if c >= 1.0:
        return 255
    return int(c * 255)


def circle(cx, cy, r, color, alpha=255):
    cx, cy, r = cx * SS, cy * SS, r * SS
    x0, x1 = int(cx - r - 1), int(cx + r + 1)
    y0, y1 = int(cy - r - 1), int(cy + r + 1)
    cr, cg, cb = color
    sqrt = math.sqrt
    for y in range(max(0, y0), min(H, y1 + 1)):
        dy = y - cy
        base = y * W * 3
        for x in range(max(0, x0), min(W, x1 + 1)):
            dx = x - cx
            a = _aa(r - sqrt(dx * dx + dy * dy))
            if a:
                a = (alpha * a) // 255
                i = base + x * 3
                if a >= 255:
                    buf[i] = cr
                    buf[i + 1] = cg
                    buf[i + 2] = cb
                elif a:
                    inv = 255 - a
                    buf[i] = (cr * a + buf[i] * inv) // 255
                    buf[i + 1] = (cg * a + buf[i + 1] * inv) // 255
                    buf[i + 2] = (cb * a + buf[i + 2] * inv) // 255


def ellipse(cx, cy, rx, ry, color, alpha=255):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    x0, x1 = int(cx - rx - 1), int(cx + rx + 1)
    y0, y1 = int(cy - ry - 1), int(cy + ry + 1)
    cr, cg, cb = color
    sqrt = math.sqrt
    m = min(rx, ry)
    for y in range(max(0, y0), min(H, y1 + 1)):
        ny = (y - cy) / ry
        base = y * W * 3
        for x in range(max(0, x0), min(W, x1 + 1)):
            nx = (x - cx) / rx
            a = _aa((1.0 - sqrt(nx * nx + ny * ny)) * m)
            if a:
                a = (alpha * a) // 255
                i = base + x * 3
                if a >= 255:
                    buf[i] = cr
                    buf[i + 1] = cg
                    buf[i + 2] = cb
                elif a:
                    inv = 255 - a
                    buf[i] = (cr * a + buf[i] * inv) // 255
                    buf[i + 1] = (cg * a + buf[i + 1] * inv) // 255
                    buf[i + 2] = (cb * a + buf[i + 2] * inv) // 255


def rrect(x, y, w, h, r, color, alpha=255):
    """Filled rounded rectangle; x, y, w, h, r in logical units."""
    x, y, w, h, r = x * SS, y * SS, w * SS, h * SS, r * SS
    x0, x1 = int(x - 1), int(x + w + 1)
    y0, y1 = int(y - 1), int(y + h + 1)
    ix, iy = x + r, y + r          # inner corner centres
    jx, jy = x + w - r, y + h - r
    for yy in range(max(0, y0), min(H, y1 + 1)):
        for xx in range(max(0, x0), min(W, x1 + 1)):
            qx = min(max(xx, ix), jx)
            qy = min(max(yy, iy), jy)
            d = r - math.hypot(xx - qx, yy - qy)
            if xx < ix and yy < iy:
                d = r - math.hypot(xx - ix, yy - iy)
            elif xx > jx and yy < iy:
                d = r - math.hypot(xx - jx, yy - iy)
            elif xx < ix and yy > jy:
                d = r - math.hypot(xx - ix, yy - jy)
            elif xx > jx and yy > jy:
                d = r - math.hypot(xx - jx, yy - jy)
            else:
                d = min(xx - x, x + w - xx, yy - y, y + h - yy)
            a = _aa(d)
            if a:
                blend_px(xx, yy, color, (alpha * a) // 255)


def polygon(points, color, alpha=255):
    """Filled polygon from logical (x, y) points, even-odd with AA edge."""
    pts = [(px * SS, py * SS) for px, py in points]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = int(min(xs) - 1), int(max(xs) + 1)
    y0, y1 = int(min(ys) - 1), int(max(ys) + 1)
    n = len(pts)
    for y in range(max(0, y0), min(H, y1 + 1)):
        for x in range(max(0, x0), min(W, x1 + 1)):
            # distance to the nearest edge, and winding test at pixel centre
            inside = False
            dmin = 1e18
            j = n - 1
            for i in range(n):
                xi, yi = pts[i]
                xj, yj = pts[j]
                # segment distance
                dx, dy = xj - xi, yj - yi
                seg2 = dx * dx + dy * dy
                t = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((x - xi) * dx + (y - yi) * dy) / seg2))
                ex, ey = xi + t * dx - x, yi + t * dy - y
                dmin = min(dmin, math.hypot(ex, ey))
                if (yi > y) != (yj > y):
                    xint = xi + (y - yi) * (xj - xi) / (yj - yi)
                    if x < xint:
                        inside = not inside
                j = i
            if inside:
                a = _aa(dmin)
                if a:
                    blend_px(x, y, color, (alpha * a) // 255)
            else:
                a = _aa(-dmin + 1.0)
                if a:
                    blend_px(x, y, color, (alpha * a) // 255)


def thick_line(x1, y1, x2, y2, width, color, alpha=255):
    """A line with round caps: circles stamped along the segment."""
    length = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(length / max(4.0, width * 0.3)))
    for s in range(steps + 1):
        t = s / steps
        circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, width / 2, color, alpha)


def arc(cx, cy, r, a0, a1, width, color, alpha=255):
    """An arc from angle a0 to a1 (degrees, 0 = east, clockwise down)."""
    steps = max(4, int(abs(a1 - a0) * r / 6))
    for s in range(steps + 1):
        t = s / steps
        ang = math.radians(a0 + (a1 - a0) * t)
        circle(cx + r * math.cos(ang), cy + r * math.sin(ang), width / 2, color, alpha)


def heart(cx, cy, size, color, alpha=255):
    """A plump little heart centred at (cx, cy); size = half width."""
    circle(cx - size * 0.52, cy - size * 0.28, size * 0.55, color, alpha)
    circle(cx + size * 0.52, cy - size * 0.28, size * 0.55, color, alpha)
    polygon([
        (cx - size * 0.98, cy - size * 0.05),
        (cx + size * 0.98, cy - size * 0.05),
        (cx, cy + size * 1.05),
    ], color, alpha)


def sparkle(cx, cy, size, color, alpha=255):
    """A four-point sparkle star."""
    polygon([
        (cx, cy - size),
        (cx + size * 0.26, cy - size * 0.26),
        (cx + size, cy),
        (cx + size * 0.26, cy + size * 0.26),
        (cx, cy + size),
        (cx - size * 0.26, cy + size * 0.26),
        (cx - size, cy),
        (cx - size * 0.26, cy - size * 0.26),
    ], color, alpha)


def steam_curl(x, base_y, height, sway, width, color, alpha):
    """A wavy curl of steam rising from (x, base_y)."""
    steps = 42
    for s in range(steps + 1):
        t = s / steps
        xx = x + math.sin(t * math.pi * 1.6) * sway * t
        yy = base_y - height * t
        r = width * (0.55 + 0.45 * t)
        circle(xx, yy, r, color, int(alpha * (1.0 - t * 0.55)))


# ---------------------------------------------------------------- palette
BG_TOP = (255, 244, 224)
BG_BOT = (255, 207, 158)
GLOW = (255, 233, 196)
BOKEH = (255, 250, 238)
TABLE = (224, 166, 118)
TABLE_EDGE = (199, 139, 94)
SHADOW = (166, 110, 70)
BODY = (255, 250, 240)
BODY_SHADE = (243, 227, 203)
CORAL = (255, 122, 89)
CORAL_DARK = (238, 99, 71)
METAL = (178, 192, 199)
AMBER = (255, 193, 40)
SCREEN = (38, 50, 56)
EYE_WHITE = (255, 255, 255)
PUPIL = (33, 43, 48)
EYE_SPARK = (255, 255, 255)
CHEEK = (255, 160, 130)
CUP = (255, 255, 255)
CUP_SHADE = (236, 228, 218)
SLEEVE = (255, 138, 101)
COFFEE_TOP = (168, 122, 90)
COFFEE = (122, 84, 64)
STEAM = (255, 255, 255)


# ---------------------------------------------------------------- scene
def draw_scene():
    fill_background(BG_TOP, BG_BOT)

    # warm halo behind the robot
    ellipse(512, 428, 336, 336, GLOW, 110)
    ellipse(512, 428, 250, 250, GLOW, 70)

    # soft cafe bokeh
    for (bx, by, br, ba) in [
        (120, 180, 34, 60), (196, 300, 20, 50), (884, 168, 28, 60),
        (838, 316, 18, 46), (92, 470, 16, 44), (928, 500, 22, 44),
        (300, 110, 14, 40), (716, 96, 16, 40),
    ]:
        circle(bx, by, br, BOKEH, ba)

    # two hanging cafe lamps
    for lx in (178, 846):
        thick_line(lx, 0, lx, 74, 7, (150, 116, 88), 255)
        polygon([(lx - 46, 118), (lx + 46, 118), (lx + 20, 72), (lx - 20, 72)],
                CORAL, 255)
        circle(lx, 126, 15, (255, 224, 138), 255)
        ellipse(lx, 128, 74, 74, (255, 226, 150), 42)

    # cafe counter the robot stands on
    rect(0, 806, 1024, 218, TABLE)
    rect(0, 806, 1024, 24, TABLE_EDGE)
    ellipse(512, 842, 246, 30, SHADOW, 66)

    # ---- robot ------------------------------------------------------
    # feet and legs
    rrect(388, 788, 100, 46, 20, CORAL_DARK)
    rrect(536, 788, 100, 46, 20, CORAL_DARK)
    rrect(418, 752, 50, 46, 10, BODY_SHADE)
    rrect(556, 752, 50, 46, 10, BODY_SHADE)

    # left arm waving out to the side
    thick_line(366, 566, 272, 664, 54, BODY)
    circle(268, 670, 30, CORAL)

    # body
    rrect(352, 452, 320, 332, 72, BODY)
    ellipse(512, 648, 118, 102, BODY_SHADE, 150)
    heart(512, 556, 30, CORAL)

    # ears (behind the head)
    circle(298, 332, 47, CORAL)
    circle(726, 332, 47, CORAL)
    circle(298, 332, 24, BODY)
    circle(726, 332, 24, BODY)

    # antenna
    thick_line(512, 176, 512, 108, 14, METAL)
    circle(512, 90, 27, AMBER)
    circle(503, 81, 9, (255, 236, 170))

    # head
    rrect(302, 168, 420, 322, 92, BODY)

    # face screen
    rrect(344, 210, 336, 238, 62, SCREEN)
    ellipse(408, 252, 74, 26, (255, 255, 255), 34)

    # big glossy eyes
    for ex in (443, 581):
        ellipse(ex, 318, 27, 39, EYE_WHITE)
        ellipse(ex + 3, 326, 16, 24, PUPIL)
        circle(ex - 5, 306, 7, EYE_SPARK)
        circle(ex + 8, 338, 4, EYE_SPARK)

    # rosy cheeks and a happy smile
    ellipse(394, 376, 23, 13, CHEEK, 210)
    ellipse(630, 376, 23, 13, CHEEK, 210)
    arc(512, 352, 27, 25, 155, 8, EYE_WHITE)

    # right arm reaching in to hug the cup
    thick_line(652, 584, 612, 660, 50, BODY)

    # ---- the cup of coffee, hugged in front --------------------------
    ellipse(512, 792, 128, 19, CUP_SHADE)                    # saucer
    polygon([(404, 636), (620, 636), (602, 770), (422, 770)], CUP)   # cup body
    polygon([(560, 636), (620, 636), (602, 770), (566, 770)], CUP_SHADE, 160)
    # handle on the right
    circle(642, 692, 38, CUP)
    circle(642, 692, 23, BODY_SHADE)
    # sleeve with a tiny heart
    polygon([(414, 688), (610, 688), (604, 740), (420, 740)], SLEEVE)
    heart(512, 713, 14, CUP)
    # the coffee itself
    ellipse(512, 636, 104, 23, COFFEE_TOP)
    ellipse(512, 636, 78, 16, COFFEE)
    ellipse(486, 631, 26, 7, (196, 152, 116), 160)

    # both hands on the cup
    circle(404, 688, 29, CORAL)
    circle(618, 688, 29, CORAL)

    # steam curls
    steam_curl(474, 606, 84, 17, 10, STEAM, 180)
    steam_curl(526, 610, 104, 21, 11, STEAM, 165)
    steam_curl(560, 604, 74, 14, 9, STEAM, 145)

    # a few warm accents
    sparkle(208, 452, 22, AMBER, 220)
    sparkle(822, 428, 18, AMBER, 200)
    sparkle(772, 196, 14, CORAL, 190)
    heart(168, 636, 15, CORAL, 190)
    heart(862, 620, 12, CORAL, 170)


# ---------------------------------------------------------------- output
def downscale():
    """Box-downsample the device buffer to LOGICAL x LOGICAL RGB rows."""
    rows = []
    stride = W * 3
    for y in range(LOGICAL):
        row = bytearray(LOGICAL * 3)
        top = (y * SS) * stride
        bot = top + stride
        for x in range(LOGICAL):
            i = top + x * SS * 3
            j = bot + x * SS * 3
            o = x * 3
            row[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) // 4
            row[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] + buf[j + 4]) // 4
            row[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] + buf[j + 5]) // 4
        rows.append(bytes(row))
    return rows


def encode_png(rows):
    raw = bytearray()
    for row in rows:
        raw.append(0)  # filter: none
        raw += row
    comp = zlib.compress(bytes(raw), 9)

    def chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", LOGICAL, LOGICAL, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp)
            + chunk(b"IEND", b""))


def main():
    draw_scene()
    png = encode_png(downscale())
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        path = out
    except OSError:
        path = "entry.png"
    with open(path, "wb") as fh:
        fh.write(png)
    print("wrote", path, len(png), "bytes")


if __name__ == "__main__":
    main()
