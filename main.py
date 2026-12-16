#!/usr/bin/env python3
"""Snowman on His First Beach Job: The Melting Ice Cream Seller.

One original 1024x1024 picture, drawn procedurally with the pure
standard library (signed-distance shapes with anti-aliased edges,
soft shading, and a hand-rolled PNG writer). No assets, no network.
The gag: a proud snowman ice-cream seller in full beach sun, giving
a brave thumbs-up while he melts into his own puddle.
"""
import math
import os
import struct
import zlib

W = H = 1024
PX = bytearray(W * H * 3)


def clamp(v, lo=0, hi=255):
    return lo if v < lo else hi if v > hi else int(v)


def blend(x, y, color, a):
    if a <= 0.0 or x < 0 or y < 0 or x >= W or y >= H:
        return
    if a > 1.0:
        a = 1.0
    i = (y * W + x) * 3
    ia = 1.0 - a
    PX[i] = clamp(PX[i] * ia + color[0] * a)
    PX[i + 1] = clamp(PX[i + 1] * ia + color[1] * a)
    PX[i + 2] = clamp(PX[i + 2] * ia + color[2] * a)


def mix(c1, c2, t):
    return (c1[0] + (c2[0] - c1[0]) * t,
            c1[1] + (c2[1] - c1[1]) * t,
            c1[2] + (c2[2] - c1[2]) * t)


def vgrad(y0, y1, top, bottom):
    for y in range(max(0, y0), min(H, y1)):
        t = (y - y0) / max(1, (y1 - y0 - 1))
        c = mix(top, bottom, t)
        row = bytes((clamp(c[0]), clamp(c[1]), clamp(c[2]))) * W
        PX[y * W * 3:(y + 1) * W * 3] = row


def shape(x0, y0, x1, y1, dist_fn, color_fn):
    """Fill pixels whose signed distance <= 0, AA over ~1.6 px."""
    for y in range(max(0, int(y0)), min(H, int(y1) + 1)):
        for x in range(max(0, int(x0)), min(W, int(x1) + 1)):
            d = dist_fn(x + 0.5, y + 0.5)
            if d < 0.8:
                a = 1.0 if d < -0.8 else 0.5 - d / 1.6
                color, alpha = color_fn(x + 0.5, y + 0.5)
                blend(x, y, color, a * alpha)


def disc(cx, cy, r, color, alpha=1.0):
    shape(cx - r - 2, cy - r - 2, cx + r + 2, cy + r + 2,
          lambda x, y: math.hypot(x - cx, y - cy) - r,
          lambda x, y: (color, alpha))


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
    cs, sn = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 2

    def dist(x, y):
        dx, dy = x - cx, y - cy
        u = (dx * cs + dy * sn) / rx
        v = (-dx * sn + dy * cs) / ry
        return (math.hypot(u, v) - 1.0) * min(rx, ry)

    shape(cx - ext, cy - ext, cx + ext, cy + ext, dist,
          lambda x, y: (color, alpha))


def capsule(x1, y1, x2, y2, w, color, alpha=1.0):
    dx, dy = x2 - x1, y2 - y1
    ln2 = dx * dx + dy * dy or 1.0

    def dist(x, y):
        t = ((x - x1) * dx + (y - y1) * dy) / ln2
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        return math.hypot(x - (x1 + dx * t), y - (y1 + dy * t)) - w

    shape(min(x1, x2) - w - 2, min(y1, y2) - w - 2,
          max(x1, x2) + w + 2, max(y1, y2) + w + 2, dist,
          lambda x, y: (color, alpha))


def poly(points, color, alpha=1.0):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    n = len(points)

    def dist(x, y):
        inside = False
        best = 1e18
        for i in range(n):
            ax, ay = points[i]
            bx, by = points[(i + 1) % n]
            if (ay > y) != (by > y):
                if x < ax + (y - ay) * (bx - ax) / (by - ay):
                    inside = not inside
            dx, dy = bx - ax, by - ay
            ln2 = dx * dx + dy * dy or 1.0
            t = ((x - ax) * dx + (y - ay) * dy) / ln2
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            d = math.hypot(x - (ax + dx * t), y - (ay + dy * t))
            if d < best:
                best = d
        return -best if inside else best

    shape(min(xs) - 2, min(ys) - 2, max(xs) + 2, max(ys) + 2, dist,
          lambda x, y: (color, alpha))


def rrect(x0, y0, x1, y1, r, color, alpha=1.0):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hx, hy = (x1 - x0) / 2 - r, (y1 - y0) / 2 - r

    def dist(x, y):
        qx = abs(x - cx) - hx
        qy = abs(y - cy) - hy
        return math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r

    shape(x0 - 2, y0 - 2, x1 + 2, y1 + 2, dist,
          lambda x, y: (color, alpha))


def arc(cx, cy, r, a0, a1, w, color, alpha=1.0):
    steps = max(8, int(abs(a1 - a0) * r / 6))
    prev = None
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        p = (cx + r * math.cos(a), cy + r * math.sin(a))
        if prev:
            capsule(prev[0], prev[1], p[0], p[1], w, color, alpha)
        prev = p


def snowball(cx, cy, rx, ry, rot=0.0):
    """A shaded snow mass: bright top-left, cool blue shade low-right."""
    cs, sn = math.cos(rot), math.sin(rot)
    ext = max(rx, ry) + 2
    light = (255, 255, 255)
    mid = (238, 246, 255)
    shade = (168, 200, 235)

    def dist(x, y):
        dx, dy = x - cx, y - cy
        u = (dx * cs + dy * sn) / rx
        v = (-dx * sn + dy * cs) / ry
        return (math.hypot(u, v) - 1.0) * min(rx, ry)

    def color(x, y):
        t = ((x - cx) / rx * 0.55 + (y - cy) / ry * 0.85 + 1.0) / 2.0
        t = 0.0 if t < 0 else 1.0 if t > 1 else t
        c = mix(light, mid, min(1.0, t * 1.6)) if t < 0.55 \
            else mix(mid, shade, (t - 0.55) / 0.45)
        return c, 1.0

    shape(cx - ext, cy - ext, cx + ext, cy + ext, dist, color)
    ellipse(cx - rx * 0.38, cy - ry * 0.48, rx * 0.34, ry * 0.2,
            (255, 255, 255), 0.55, rot - 0.5)


FONT = {
    'I': ["###", " # ", " # ", " # ", "###"],
    'C': [" ##", "#  ", "#  ", "#  ", " ##"],
    'E': ["###", "#  ", "## ", "#  ", "###"],
    'R': ["## ", "# #", "## ", "# #", "# #"],
    'A': [" # ", "# #", "###", "# #", "# #"],
    'M': ["# #", "###", "###", "# #", "# #"],
    ' ': ["   ", "   ", "   ", "   ", "   "],
    '!': [" # ", " # ", " # ", "   ", " # "],
}


def text(cx, cy, s, scale, color):
    wch = 4 * scale
    total = wch * len(s) - scale
    x = cx - total / 2
    for ch in s:
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, cell in enumerate(row):
                if cell == '#':
                    rrect(x + gx * scale, cy + gy * scale,
                          x + (gx + 1) * scale - 1.5,
                          cy + (gy + 1) * scale - 1.5,
                          scale * 0.32, color)
        x += wch


def drip(x, y, length, w, color=(225, 242, 255), alpha=0.95):
    capsule(x, y, x, y + length, w, color, alpha)
    disc(x, y + length + w * 0.7, w * 1.25, color, alpha)
    disc(x - w * 0.35, y + length * 0.45, w * 0.32, (255, 255, 255), 0.8)


def cone_treat(cx, cy, s, scoop, drip_len=26):
    """A waffle cone with a melting scoop, tip down at (cx, cy+s)."""
    poly([(cx - 30 * s, cy), (cx + 30 * s, cy), (cx, cy + 92 * s)],
         (222, 158, 82))
    for k in (-1, 0, 1):
        capsule(cx + k * 18 * s - 8 * s, cy + 6 * s,
                cx + k * 6 * s, cy + 70 * s, 2.6 * s, (186, 118, 52), 0.8)
        capsule(cx + k * 18 * s + 8 * s, cy + 6 * s,
                cx + k * 6 * s, cy + 70 * s, 2.6 * s, (186, 118, 52), 0.8)
    disc(cx - 20 * s, cy - 8 * s, 24 * s, scoop)
    disc(cx + 20 * s, cy - 8 * s, 24 * s, scoop)
    disc(cx, cy - 34 * s, 30 * s, scoop)
    ellipse(cx - 12 * s, cy - 46 * s, 13 * s, 8 * s, (255, 255, 255), 0.5, -0.5)
    drip(cx - 26 * s, cy + 2 * s, drip_len * s, 5.5 * s, scoop, 0.95)
    drip(cx + 24 * s, cy + 4 * s, drip_len * 0.7 * s, 5 * s, scoop, 0.95)
    disc(cx + 4 * s, cy - 66 * s, 8 * s, (228, 40, 70))
    capsule(cx + 4 * s, cy - 72 * s, cx + 14 * s, cy - 86 * s, 2.2 * s,
            (90, 60, 30))


def background():
    vgrad(0, 560, (64, 178, 235), (178, 236, 250))
    # blazing sun, top right, with triangular rays
    sx, sy = 862, 148
    for i in range(12):
        a = i * math.pi / 6 + 0.26
        spread = 0.13
        poly([(sx + 96 * math.cos(a - spread), sy + 96 * math.sin(a - spread)),
              (sx + 168 * math.cos(a), sy + 168 * math.sin(a)),
              (sx + 96 * math.cos(a + spread), sy + 96 * math.sin(a + spread))],
             (255, 196, 40), 0.9)
    disc(sx, sy, 118, (255, 214, 64), 0.35)
    disc(sx, sy, 92, (255, 222, 84))
    disc(sx, sy, 76, (255, 236, 140))
    ellipse(sx - 26, sy - 30, 30, 18, (255, 252, 210), 0.8, -0.5)
    # clouds
    for cx, cy, s in [(170, 120, 1.0), (470, 84, 0.75), (660, 190, 0.6)]:
        for dx, dy, r in [(-58, 8, 34), (0, -12, 46), (58, 6, 36), (6, 14, 40)]:
            disc(cx + dx * s, cy + dy * s, r * s, (255, 255, 255), 0.95)
        ellipse(cx, cy + 24 * s, 78 * s, 16 * s, (210, 238, 252), 0.7)
    # sea
    vgrad(500, 690, (28, 160, 205), (94, 214, 228))
    for wx, wy, wl in [(110, 556, 74), (330, 538, 58), (560, 562, 80),
                       (830, 544, 66), (200, 606, 88), (480, 614, 62),
                       (740, 600, 84), (90, 646, 64), (900, 642, 72),
                       (390, 656, 78)]:
        for k in range(13):
            t0, t1 = k / 13, (k + 1) / 13
            capsule(wx - wl / 2 + wl * t0,
                    wy - 13 * math.sin(t0 * math.pi),
                    wx - wl / 2 + wl * t1,
                    wy - 13 * math.sin(t1 * math.pi),
                    3.6, (255, 255, 255), 0.65)
    # sand, with a foam edge where the sea meets it
    vgrad(668, 1024, (252, 224, 158), (240, 196, 116))
    ellipse(512, 674, 560, 20, (255, 255, 255), 0.9)
    ellipse(240, 688, 300, 13, (255, 255, 255), 0.55)
    ellipse(800, 690, 260, 12, (255, 255, 255), 0.5)
    for dx, dy in [(120, 780), (250, 940), (880, 820), (960, 960),
                   (90, 900), (700, 960), (560, 790)]:
        ellipse(dx, dy, 26, 7, (226, 178, 102), 0.55)
    # heat shimmer rising off the hot sand, faint and wavy
    for hx, hy in [(150, 760), (952, 780)]:
        pts = [(hx + 11 * math.sin(t * 5.2), hy - t * 74)
               for t in (i / 14 for i in range(15))]
        for p, q in zip(pts, pts[1:]):
            capsule(p[0], p[1], q[0], q[1], 3.4, (255, 255, 255), 0.38)


def cart():
    """Striped-umbrella ice cream cart on the right."""
    ellipse(752, 918, 215, 30, (214, 164, 92), 0.55)
    capsule(752, 470, 752, 806, 9, (120, 84, 52))
    # umbrella canopy: alternating pink / cream wedges
    cx, cy, rx, ry = 752, 452, 252, 128
    for i in range(8):
        a0 = math.pi + i * math.pi / 8
        a1 = math.pi + (i + 1) * math.pi / 8
        col = (244, 92, 130) if i % 2 == 0 else (255, 244, 222)
        pts = [(cx, cy)]
        for k in range(9):
            a = a0 + (a1 - a0) * k / 8
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        poly(pts, col)
        mx = cx + rx * math.cos((a0 + a1) / 2)
        disc(mx, cy + 4, 17, col)
    arc(cx, cy, rx, math.pi, 2 * math.pi, 4, (214, 64, 104), 0.0)
    capsule(cx, cy - ry - 26, cx, cy - ry + 6, 6, (120, 84, 52))
    disc(cx, cy - ry - 32, 12, (244, 92, 130))
    # cart body
    rrect(578, 640, 926, 852, 26, (255, 250, 240))
    rrect(578, 640, 926, 700, 26, (244, 92, 130))
    rrect(578, 676, 926, 700, 4, (244, 92, 130))
    for i in range(7):
        x = 606 + i * 50
        capsule(x, 648, x, 692, 9, (255, 244, 222), 0.9)
    rrect(600, 716, 904, 792, 18, (255, 238, 214))
    text(752, 726, "ICE CREAM", 7.2, (214, 52, 96))
    for dot_x, dot_c in [(632, (255, 150, 180)), (752, (255, 196, 40)),
                         (872, (140, 220, 190))]:
        disc(dot_x, 826, 11, dot_c)
    # wheels + handle
    for wx in (648, 856):
        disc(wx, 880, 42, (90, 62, 44))
        disc(wx, 880, 26, (255, 244, 222))
        disc(wx, 880, 10, (244, 92, 130))
        for a in (0.4, 1.45, 2.5, 3.55, 4.6, 5.65):
            capsule(wx, 880, wx + 24 * math.cos(a), 880 + 24 * math.sin(a),
                    4, (160, 116, 78))
    capsule(926, 716, 978, 672, 8, (120, 84, 52))
    # tubs of scoops on top, all dripping in the heat
    for tx, col in [(648, (255, 150, 180)), (752, (255, 240, 200)),
                    (856, (150, 225, 195))]:
        rrect(tx - 42, 596, tx + 42, 646, 10, (196, 222, 238))
        disc(tx - 20, 598, 24, col)
        disc(tx + 20, 598, 24, col)
        disc(tx, 578, 27, col)
        ellipse(tx - 10, 566, 11, 6, (255, 255, 255), 0.55, -0.5)
        drip(tx - 34, 612, 20, 5, col)
        drip(tx + 32, 614, 14, 4.5, col)


def snowman():
    cx = 352
    # his own melt puddle, glossy, with a brave little reflection streak
    ellipse(cx + 6, 902, 252, 52, (150, 210, 240), 0.9)
    ellipse(cx + 6, 894, 228, 42, (196, 234, 252), 0.95)
    ellipse(cx - 60, 886, 96, 15, (255, 255, 255), 0.75, -0.06)
    ellipse(cx + 120, 910, 62, 10, (255, 255, 255), 0.6, 0.05)
    for px, py, pr in [(128, 922, 26), (596, 930, 20), (210, 946, 15)]:
        ellipse(px, py, pr, pr * 0.32, (196, 234, 252), 0.9)
    ellipse(cx, 884, 215, 34, (140, 180, 220), 0.35)
    # sagging body: wide melted base, belly, squashed tilted head
    snowball(cx, 758, 198, 142)
    snowball(cx - 4, 566, 150, 138)
    snowball(cx + 10, 372, 124, 112, rot=0.07)
    # melt drips running down every tier
    for dx, dy, ln, w in [(-168, 720, 66, 11), (-96, 806, 44, 9),
                          (150, 700, 78, 12), (196, 782, 40, 9),
                          (-128, 540, 52, 10), (128, 516, 62, 10),
                          (-104, 402, 46, 9), (112, 380, 56, 10),
                          (60, 452, 34, 8)]:
        drip(cx + dx, dy, ln, w)
    drip(cx - 40, 470, 30, 7)
    # striped vendor apron over the belly, already sliding sideways
    poly([(cx - 96, 512), (cx + 104, 500), (cx + 128, 742),
          (cx - 116, 756)], (255, 252, 246))
    for i in range(5):
        x0 = cx - 76 + i * 42
        capsule(x0, 516 - i * 2, x0 + 10, 744, 10, (244, 92, 130), 0.85)
    poly([(cx - 96, 512), (cx + 104, 500), (cx + 108, 536),
          (cx - 92, 548)], (244, 92, 130))
    rrect(cx + 44, 556, cx + 104, 592, 8, (255, 224, 120))
    disc(cx + 74, 574, 9, (244, 92, 130))
    # coal buttons, the lowest one sliding off in a melt streak
    disc(cx - 6, 640, 13, (44, 48, 64))
    disc(cx - 2, 700, 13, (44, 48, 64))
    capsule(cx + 34, 742, cx + 52, 800, 6, (190, 220, 245), 0.9)
    disc(cx + 56, 812, 12, (44, 48, 64))
    # bow tie at the neck
    poly([(cx + 2, 478), (cx - 52, 452), (cx - 52, 504)], (40, 170, 190))
    poly([(cx + 6, 478), (cx + 60, 452), (cx + 60, 504)], (40, 170, 190))
    disc(cx + 4, 478, 14, (24, 130, 152))
    # twig arms: left gives a brave thumbs-up, right offers a cone
    twig = (110, 74, 44)
    capsule(cx - 128, 556, cx - 238, 452, 11, twig)
    capsule(cx - 238, 452, cx - 268, 392, 8, twig)
    capsule(cx - 238, 452, cx - 206, 404, 7, twig)
    capsule(cx - 268, 392, cx - 252, 348, 9, twig)
    capsule(cx - 252, 348, cx - 228, 366, 7, twig)
    capsule(cx + 132, 548, cx + 232, 612, 11, twig)
    capsule(cx + 232, 612, cx + 268, 580, 7, twig)
    capsule(cx + 232, 612, cx + 262, 634, 7, twig)
    cone_treat(cx + 252, 520, 0.92, (255, 150, 180), 34)
    # paper soda-jerk cap, tilted, one corner wilting
    poly([(cx - 88, 292), (cx + 96, 272), (cx + 78, 210),
          (cx - 62, 226)], (255, 252, 246))
    poly([(cx - 88, 292), (cx + 96, 272), (cx + 92, 244),
          (cx - 84, 264)], (244, 92, 130))
    poly([(cx + 78, 210), (cx + 122, 238), (cx + 92, 262)], (238, 232, 220))
    capsule(cx - 40, 224, cx - 30, 262, 5, (220, 214, 200), 0.9)
    capsule(cx + 26, 216, cx + 34, 254, 5, (220, 214, 200), 0.9)
    # face: brave grin, one coal eye sliding down his cheek
    disc(cx - 40, 356, 15, (38, 42, 58))
    disc(cx - 45, 350, 5, (255, 255, 255))
    capsule(cx + 52, 352, cx + 60, 392, 5, (190, 220, 245), 0.9)
    disc(cx + 62, 404, 14, (38, 42, 58))
    disc(cx + 57, 398, 5, (255, 255, 255))
    arc(cx - 40, 330, 26, math.pi * 1.15, math.pi * 1.75, 6, (90, 64, 44))
    arc(cx + 52, 330, 26, math.pi * 1.2, math.pi * 1.8, 6, (90, 64, 44))
    # drooping carrot nose, bent by the heat
    poly([(cx - 4, 382), (cx + 34, 392), (cx + 96, 446),
          (cx + 78, 458), (cx + 8, 414)], (246, 128, 36))
    capsule(cx + 34, 402, cx + 52, 424, 4, (214, 96, 22), 0.9)
    capsule(cx + 58, 420, cx + 72, 438, 4, (214, 96, 22), 0.9)
    drip(cx + 88, 452, 22, 5, (246, 160, 70))
    # wide brave grin with a gap tooth
    arc(cx + 2, 408, 52, math.pi * 0.12, math.pi * 0.88, 8, (70, 52, 60))
    rrect(cx - 16, 448, cx + 2, 470, 4, (255, 255, 255))
    ellipse(cx - 84, 420, 30, 17, (255, 150, 160), 0.65, -0.2)
    ellipse(cx + 92, 428, 28, 16, (255, 150, 160), 0.65, 0.2)
    # sweat drops flying off
    for dx, dy, s, a in [(-150, 300, 1.0, -0.7), (-176, 372, 0.8, -1.0),
                         (168, 306, 0.9, 0.7), (186, 392, 0.7, 1.0),
                         (-132, 222, 0.7, -0.5)]:
        ex, ey = cx + dx, dy
        ellipse(ex, ey, 11 * s, 17 * s, (110, 200, 245), 0.95, a)
        disc(ex - 3 * s, ey - 5 * s, 3.5 * s, (255, 255, 255), 0.9)


def extras():
    # shocked crab, bottom left
    cx, cy = 128, 962
    ellipse(cx, cy, 52, 34, (240, 92, 70))
    ellipse(cx, cy - 8, 40, 24, (252, 130, 96))
    for sgn in (-1, 1):
        capsule(cx + sgn * 20, cy - 26, cx + sgn * 26, cy - 52, 5,
                (240, 92, 70))
        disc(cx + sgn * 27, cy - 58, 13, (255, 255, 255))
        disc(cx + sgn * 27, cy - 56, 6, (38, 42, 58))
        disc(cx + sgn * 66, cy - 30, 24, (240, 92, 70))
        poly([(cx + sgn * 66, cy - 52), (cx + sgn * 96, cy - 66),
              (cx + sgn * 84, cy - 34)], (252, 130, 96))
        for k in range(3):
            capsule(cx + sgn * 44, cy + 16 + k * 8,
                    cx + sgn * (78 + k * 8), cy + 34 + k * 6, 6,
                    (240, 92, 70))
    disc(cx, cy + 12, 9, (120, 44, 36))
    # beach ball, bottom right of the puddle
    bx, by, br = 668, 946, 46
    disc(bx, by, br, (255, 255, 255))
    for a0, col in [(0.3, (244, 92, 130)), (2.4, (64, 178, 235)),
                    (4.5, (255, 196, 40))]:
        pts = [(bx, by)]
        for k in range(9):
            a = a0 + 1.5 * k / 8
            pts.append((bx + br * math.cos(a), by + br * math.sin(a)))
        poly(pts, col)
    disc(bx, by, 11, (255, 255, 255))
    ellipse(bx - 16, by - 20, 14, 8, (255, 255, 255), 0.6, -0.6)
    # seagull overhead, unimpressed
    gx, gy = 566, 238
    capsule(gx - 34, gy + 2, gx - 84, gy - 26, 10, (255, 255, 255))
    capsule(gx - 30, gy + 8, gx - 76, gy + 22, 9, (255, 255, 255))
    ellipse(gx, gy, 46, 25, (255, 255, 255), 1.0, -0.12)
    ellipse(gx - 4, gy - 4, 32, 15, (214, 232, 244), 1.0, -0.35)
    disc(gx + 46, gy - 16, 20, (255, 255, 255))
    poly([(gx + 63, gy - 19), (gx + 97, gy - 10), (gx + 63, gy - 3)],
         (246, 160, 40))
    disc(gx + 51, gy - 20, 4.5, (38, 42, 58))
    capsule(gx + 8, gy + 22, gx + 16, gy + 40, 3.5, (246, 160, 40))
    # starfish on the sand
    sx, sy = 916, 962
    for i in range(5):
        a = -math.pi / 2 + i * 2 * math.pi / 5
        capsule(sx, sy, sx + 34 * math.cos(a), sy + 34 * math.sin(a), 11,
                (250, 150, 90))
    disc(sx, sy, 13, (250, 150, 90))
    disc(sx, sy, 5, (255, 210, 170))


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += PX[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data +
                struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', zlib.compress(bytes(raw), 9)) +
           chunk(b'IEND', b''))
    with open(path, 'wb') as fh:
        fh.write(png)
    return len(png)


def main():
    background()
    cart()
    snowman()
    extras()
    out_dir = os.environ.get('OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    size = write_png(os.path.join(out_dir, 'entry.png'))
    print('wrote entry.png', W, 'x', H, size, 'bytes')


if __name__ == '__main__':
    main()
