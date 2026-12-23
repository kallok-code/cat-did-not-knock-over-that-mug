"""make.fun entry — cat_image: 'The Cat Clearly Did Not Knock Over That Mug'.
Pure standard-library software renderer (no PIL, no numpy, no network).
Writes a 1024x1024 PNG to /output/entry.png (or $MAKEFUN_OUTPUT_DIR).
"""
import math
import os
import struct
import zlib
from pathlib import Path

W = H = 1024
PX = bytearray(W * H * 3)


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def blend(idx, r, g, b, cov):
    if cov <= 0:
        return
    if cov >= 255:
        PX[idx] = r
        PX[idx + 1] = g
        PX[idx + 2] = b
        return
    inv = 255 - cov
    PX[idx] = (PX[idx] * inv + r * cov) // 255
    PX[idx + 1] = (PX[idx + 1] * inv + g * cov) // 255
    PX[idx + 2] = (PX[idx + 2] * inv + b * cov) // 255


def gradient(x0, y0, x1, y1, c0, c1):
    """Vertical linear gradient rectangle."""
    x0 = max(0, int(x0)); y0 = max(0, int(y0))
    x1 = min(W, int(x1)); y1 = min(H, int(y1))
    span = max(1, y1 - y0)
    for y in range(y0, y1):
        t = (y - y0) / span
        r = int(c0[0] + (c1[0] - c0[0]) * t)
        g = int(c0[1] + (c1[1] - c0[1]) * t)
        b = int(c0[2] + (c1[2] - c0[2]) * t)
        base = y * W * 3
        for x in range(x0, x1):
            i = base + x * 3
            PX[i] = r; PX[i + 1] = g; PX[i + 2] = b


def ellipse(cx, cy, rx, ry, color, angle=0.0, alpha=255, soft=1.0):
    """Anti-aliased filled ellipse; optional rotation in degrees."""
    m = max(rx, ry) + 2
    x0 = max(0, int(cx - m)); x1 = min(W - 1, int(cx + m))
    y0 = max(0, int(cy - m)); y1 = min(H - 1, int(cy + m))
    ca = math.cos(math.radians(-angle)); sa = math.sin(math.radians(-angle))
    r, g, b = color
    a0 = alpha / 255.0
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            if angle:
                ux = dx * ca - dy * sa
                uy = dx * sa + dy * ca
            else:
                ux, uy = dx, dy
            k = (ux / rx) ** 2 + (uy / ry) ** 2
            if k <= 1.0:
                # approximate distance to edge in pixels
                dist = (1.0 - math.sqrt(k)) * min(rx, ry)
                cov = _clamp((dist + 0.5) / soft, 0.0, 1.0)
            else:
                dist = (math.sqrt(k) - 1.0) * min(rx, ry)
                cov = _clamp((0.5 - dist) / soft, 0.0, 1.0)
                if cov <= 0.0:
                    continue
            blend((y * W + x) * 3, r, g, b, int(cov * a0 * 255))


def rrect(cx, cy, w, h, rad, angle, color, alpha=255, soft=1.0):
    """Anti-aliased rotated rounded rectangle."""
    ca = math.cos(math.radians(-angle)); sa = math.sin(math.radians(-angle))
    hw, hh = w / 2.0, h / 2.0
    m = math.hypot(hw, hh) + 2
    x0 = max(0, int(cx - m)); x1 = min(W - 1, int(cx + m))
    y0 = max(0, int(cy - m)); y1 = min(H - 1, int(cy + m))
    r, g, b = color
    a0 = alpha / 255.0
    for y in range(y0, y1 + 1):
        dy = y + 0.5 - cy
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            ux = abs(dx * ca - dy * sa)
            uy = abs(dx * sa + dy * ca)
            qx = ux - hw + rad
            qy = uy - hh + rad
            d = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - rad
            cov = _clamp((0.5 - d) / soft, 0.0, 1.0)
            if cov > 0.0:
                blend((y * W + x) * 3, r, g, b, int(cov * a0 * 255))


def poly(pts, color, alpha=255):
    ys = [p[1] for p in pts]
    y0 = max(0, int(min(ys) - 1)); y1 = min(H - 1, int(max(ys) + 1))
    edges = list(zip(pts, pts[1:] + pts[:1]))
    r, g, b = color
    a0 = alpha / 255.0
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for (x1, y1e), (x2, y2e) in edges:
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                t = (yc - y1e) / (y2e - y1e)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            xa, xb = xs[k], xs[k + 1]
            if xb <= xa:
                continue
            xi0 = max(0, int(math.floor(xa)))
            xi1 = min(W - 1, int(math.floor(xb)))
            for x in range(xi0, xi1 + 1):
                cov = min(xb, x + 1.0) - max(xa, float(x))
                if cov <= 0.0:
                    continue
                blend((y * W + x) * 3, r, g, b, int(_clamp(cov, 0.0, 1.0) * a0 * 255))


def capsule(x1, y1, x2, y2, rad, color, alpha=255, soft=1.0):
    """Anti-aliased thick line segment with round caps."""
    m = rad + 2
    bx0 = max(0, int(min(x1, x2) - m)); bx1 = min(W - 1, int(max(x1, x2) + m))
    by0 = max(0, int(min(y1, y2) - m)); by1 = min(H - 1, int(max(y1, y2) + m))
    vx, vy = x2 - x1, y2 - y1
    L2 = vx * vx + vy * vy or 1.0
    r, g, b = color
    a0 = alpha / 255.0
    for y in range(by0, by1 + 1):
        py = y + 0.5
        for x in range(bx0, bx1 + 1):
            px = x + 0.5
            t = ((px - x1) * vx + (py - y1) * vy) / L2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            dx = px - (x1 + t * vx); dy = py - (y1 + t * vy)
            d = math.hypot(dx, dy)
            cov = _clamp((rad - d + 0.5) / soft, 0.0, 1.0)
            if cov > 0.0:
                blend((y * W + x) * 3, r, g, b, int(cov * a0 * 255))


def ring(cx, cy, r_out, r_in, color, alpha=255, yscale=1.0):
    """Anti-aliased ring (annulus) with optional vertical squash (ellipse ring)."""
    m = int(r_out * max(1.0, yscale)) + 2
    x0 = max(0, int(cx - m)); x1 = min(W - 1, int(cx + m))
    y0 = max(0, int(cy - m)); y1 = min(H - 1, int(cy + m))
    r, g, b = color
    a0 = alpha / 255.0
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / yscale
        for x in range(x0, x1 + 1):
            dx = x + 0.5 - cx
            d = math.hypot(dx, dy)
            cov = _clamp(0.5 - abs(d - (r_out + r_in) / 2.0) + (r_out - r_in) / 2.0, 0.0, 1.0)
            if cov > 0.0:
                blend((y * W + x) * 3, r, g, b, int(cov * a0 * 255))


# ---------------- scene ----------------

WALL_TOP = (252, 240, 220)
WALL_BOT = (235, 212, 176)
TABLE_TOP = (196, 132, 84)
TABLE_BOT = (146, 86, 48)
CAT = (224, 138, 62)
CAT_DARK = (188, 106, 42)
CAT_LIGHT = (247, 226, 192)
STRIPE = (168, 92, 34)
PINK = (232, 150, 142)
OUT = (58, 40, 30)
MUG = (248, 244, 236)
MUG_SHADE = (214, 206, 194)
BLUE = (74, 126, 166)
COFFEE = (78, 45, 26)
COFFEE_HI = (118, 74, 44)
GREEN = (124, 164, 104)
SHADOW = (70, 44, 30)


def draw_scene():
    # back wall + table
    gradient(0, 0, W, 600, WALL_TOP, WALL_BOT)
    # baseboard strip
    gradient(0, 556, W, 604, (214, 186, 148), (198, 168, 128))
    gradient(0, 552, W, 558, (176, 146, 110), (176, 146, 110))
    # framed fish picture on the wall (comic irony)
    rrect(168, 196, 176, 214, 10, 0, (150, 106, 66))
    rrect(168, 196, 148, 186, 6, 0, (240, 230, 208))
    ellipse(150, 200, 30, 15, (96, 150, 186))
    poly([(120, 200), (92, 184), (92, 216)], (96, 150, 186))
    ellipse(164, 196, 4, 4, (30, 30, 30))
    capsule(120, 250, 218, 262, 4, (176, 206, 220), alpha=210)
    gradient(0, 604, W, H, TABLE_TOP, TABLE_BOT)
    # wood grain hints
    for (yy, xx0, xx1) in [(660, 60, 360), (720, 600, 980), (840, 40, 300), (905, 120, 420), (955, 520, 990)]:
        capsule(xx0, yy, xx1, yy + 6, 3, (132, 78, 44), alpha=70)
    # soft light pool on table
    ellipse(700, 760, 380, 120, (255, 214, 156), alpha=26)

    # shadows
    ellipse(372, 884, 244, 40, SHADOW, alpha=70)
    ellipse(760, 806, 250, 54, SHADOW, alpha=56)

    # ---- spilled coffee puddle ----
    ellipse(760, 772, 190, 52, COFFEE, alpha=235)
    ellipse(870, 790, 110, 36, COFFEE, alpha=230)
    ellipse(650, 760, 90, 30, COFFEE, alpha=230)
    ellipse(985, 812, 58, 22, COFFEE, alpha=220)
    ellipse(790, 760, 120, 20, COFFEE_HI, alpha=120)
    ellipse(910, 795, 40, 9, COFFEE_HI, alpha=90)
    # droplets
    ellipse(560, 720, 14, 8, COFFEE, alpha=210)
    ellipse(1004, 742, 9, 6, COFFEE, alpha=200)
    ellipse(940, 690, 7, 5, COFFEE, alpha=190)
    # paw print in the coffee, leading back to the cat
    ellipse(590, 792, 25, 17, COFFEE, alpha=190)
    for (fx, fy) in [(563, 768), (582, 758), (604, 760), (621, 774)]:
        ellipse(fx, fy, 8, 7, COFFEE, alpha=190)

    # ---- toppled mug (opening pointing left toward the cat) ----
    rrect(720, 690, 200, 140, 46, -10, MUG)
    rrect(722, 722, 192, 74, 40, -10, MUG_SHADE, alpha=120)
    capsule(660, 640, 770, 630, 8, (255, 255, 252), alpha=170)
    ellipse(628, 674, 26, 66, BLUE, angle=-10)
    ellipse(632, 674, 16, 54, COFFEE, angle=-10)
    ellipse(630, 660, 7, 24, COFFEE_HI, angle=-10, alpha=170)
    ring(856, 676, 50, 28, MUG, alpha=255)
    ring(856, 676, 36, 28, MUG_SHADE, alpha=110)

    # ---- cat (sitting, center-left) ----
    # tail behind body, curling up on the right
    for i, (tx, ty, tr) in enumerate([(535, 830, 26), (585, 808, 25), (625, 775, 23), (652, 735, 21), (664, 692, 19)]):
        ellipse(tx, ty, tr, tr, CAT if i % 2 == 0 else CAT_DARK)
    ellipse(664, 672, 16, 16, CAT_LIGHT)

    # sitting body: wide hips + narrower chest (clear pear silhouette)
    ellipse(370, 772, 192, 112, CAT)
    ellipse(370, 610, 132, 128, CAT)
    ellipse(452, 762, 88, 104, CAT_DARK, alpha=60)
    ellipse(382, 646, 88, 106, CAT_LIGHT, alpha=236)
    # flank stripes
    for (sx, sy, sxx, syy) in [(244, 738, 292, 758), (234, 790, 284, 802), (262, 832, 304, 840)]:
        capsule(sx, sy, sxx, syy, 9, STRIPE, alpha=200)
    # hind feet peeking out at the sides
    ellipse(246, 862, 72, 36, CAT_DARK)
    ellipse(494, 862, 72, 36, CAT_DARK)
    ellipse(242, 856, 52, 22, CAT)
    ellipse(490, 856, 52, 22, CAT)
    # front legs + paws, neatly together
    capsule(336, 664, 332, 824, 32, CAT)
    capsule(412, 664, 414, 824, 32, CAT)
    ellipse(328, 852, 46, 28, CAT_LIGHT)
    ellipse(418, 852, 46, 28, CAT_LIGHT)
    # a tell-tale coffee splash on the mug-side paw
    ellipse(442, 846, 15, 10, COFFEE, alpha=200)
    ellipse(456, 862, 6, 4, COFFEE, alpha=190)

    # collar + bell
    rrect(372, 516, 240, 30, 14, 0, (58, 150, 140))
    ellipse(372, 542, 15, 15, (240, 196, 90))
    ellipse(368, 538, 5, 5, (255, 232, 160))

    # head
    ellipse(372, 365, 170, 140, CAT)
    ellipse(372, 412, 124, 80, CAT_LIGHT, alpha=200)

    # ears (crisp triangles)
    poly([(258, 300), (215, 142), (355, 232)], CAT)
    poly([(486, 300), (529, 142), (389, 232)], CAT)
    ellipse(220, 150, 15, 15, CAT)
    ellipse(524, 150, 15, 15, CAT)
    poly([(274, 262), (248, 180), (330, 226)], PINK)
    poly([(470, 262), (496, 180), (414, 226)], PINK)

    # forehead stripes
    for sx in (336, 372, 408):
        capsule(sx, 248, sx, 296 if sx == 372 else 282, 8, STRIPE, alpha=230)
    # cheek stripes
    capsule(262, 390, 304, 388, 6, STRIPE, alpha=210)
    capsule(258, 416, 296, 420, 6, STRIPE, alpha=210)
    capsule(482, 390, 440, 388, 6, STRIPE, alpha=210)
    capsule(486, 416, 448, 420, 6, STRIPE, alpha=210)

    # eyes: wide, innocent, glancing sideways away from the mug ("who, me?")
    for ex in (318, 426):
        ellipse(ex, 352, 46, 48, (255, 253, 248))
        ring(ex, 352, 48, 43, OUT, alpha=170)
        ellipse(ex - 8, 348, 27, 27, GREEN)
        ellipse(ex - 11, 344, 14, 14, (26, 20, 18))
        ellipse(ex - 17, 338, 6, 6, (255, 255, 255))
    # brows raised (innocent)
    capsule(284, 292, 342, 284, 5, STRIPE, alpha=200)
    capsule(402, 284, 460, 292, 5, STRIPE, alpha=200)

    # nose + small self-satisfied smile
    poly([(356, 408), (388, 408), (372, 426)], PINK)
    capsule(372, 426, 372, 438, 3, OUT, alpha=200)
    capsule(372, 438, 352, 448, 3, OUT, alpha=200)
    capsule(372, 438, 392, 448, 3, OUT, alpha=200)
    capsule(352, 448, 344, 442, 3, OUT, alpha=200)
    capsule(392, 448, 400, 442, 3, OUT, alpha=200)

    # whiskers
    for wy in (404, 420, 436):
        capsule(306, wy, 228, wy - 14, 2, (252, 246, 232), alpha=210)
        capsule(438, wy, 516, wy - 14, 2, (252, 246, 232), alpha=210)

def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw.extend(PX[y * stride:(y + 1) * stride])

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


def main():
    draw_scene()
    out = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    out.mkdir(parents=True, exist_ok=True)
    write_png(out / "entry.png")
    print("entry.png written", (out / "entry.png").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
