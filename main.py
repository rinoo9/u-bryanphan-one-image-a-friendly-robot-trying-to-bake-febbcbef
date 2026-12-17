"""A tiny flour-dusted kitchen robot proudly hoisting a lopsided sourdough.

Pure standard library: scanline shape fills on a supersampled buffer,
box downsample, hand-rolled PNG encoder (zlib + CRC).
"""

import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
OUT = 1024                  # final edge length
W = OUT * SS
H = OUT * SS


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 1.0 - alpha
            r, g, b = color
            buf = self.px
            for i in range(base, base + n * 3, 3):
                buf[i] = int(buf[i] * inv + r * alpha)
                buf[i + 1] = int(buf[i + 1] * inv + g * alpha)
                buf[i + 2] = int(buf[i + 2] * inv + b * alpha)

    def vgrad(self, y0, y1, top, bottom):
        for y in range(int(y0), int(y1)):
            t = (y - y0) / max(1.0, y1 - y0)
            self.span(y, 0, W - 1, mix(top, bottom, t))

    def poly(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        y_lo = max(0, int(math.floor(min(ys))))
        y_hi = min(H - 1, int(math.ceil(max(ys))))
        edges = []
        for i in range(len(pts)):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % len(pts)]
            if y1 != y2:
                edges.append((y1, y2, x1, (x2 - x1) / (y2 - y1)))
        for y in range(y_lo, y_hi + 1):
            yc = y + 0.5
            hits = []
            for (y1, y2, x1, slope) in edges:
                if (y1 <= yc < y2) or (y2 <= yc < y1):
                    hits.append(x1 + (yc - y1) * slope)
            hits.sort()
            for i in range(0, len(hits) - 1, 2):
                self.span(y, hits[i], hits[i + 1], color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, rot=0.0):
        if rot == 0.0:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y + 0.5 - cy) / ry
                if abs(t) >= 1.0:
                    continue
                dx = rx * math.sqrt(1.0 - t * t)
                self.span(y, cx - dx, cx + dx, color, alpha)
        else:
            pts = []
            ca, sa = math.cos(rot), math.sin(rot)
            for i in range(56):
                a = 2.0 * math.pi * i / 56
                ex, ey = rx * math.cos(a), ry * math.sin(a)
                pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
            self.poly(pts, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=1.0):
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        self.poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                   (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        self.circle(x1, y1, r, color, alpha)
        self.circle(x2, y2, r, color, alpha)

    def rrect(self, x0, y0, x1, y1, r, color, alpha=1.0):
        self.poly([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
                   (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
                  color, alpha)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                       (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color, alpha)

    def arc_band(self, cx, cy, rx, ry, thick, a0, a1, color, alpha=1.0):
        steps = 40
        outer, inner = [], []
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            outer.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
            inner.append((cx + (rx - thick) * math.cos(a),
                          cy + (ry - thick) * math.sin(a)))
        self.poly(outer + inner[::-1], color, alpha)


# palette (design space is 1024; S scales into the supersampled buffer)
S = float(SS)


def sc(v):
    return v * S


def draw(c):
    # ---- room: warm wall, floor, soft window glow ----
    c.vgrad(0, sc(760), (252, 231, 199), (247, 205, 158))
    c.vgrad(sc(760), H, (196, 128, 84), (158, 96, 60))
    for i in range(9):  # floor boards
        y = 760 + i * 34
        c.poly([(0, sc(y)), (W, sc(y)), (W, sc(y + 3)), (0, sc(y + 3))],
               (140, 84, 52), 0.35)
    c.ellipse(sc(800), sc(300), sc(430), sc(430), (255, 244, 214), 0.35)
    c.ellipse(sc(800), sc(300), sc(300), sc(300), (255, 248, 226), 0.35)
    # hanging lamp, top-left corner
    c.capsule(sc(150), 0, sc(150), sc(96), sc(5), (120, 84, 60))
    c.poly([(sc(84), sc(168)), (sc(216), sc(168)), (sc(178), sc(92)),
            (sc(122), sc(92))], (214, 96, 74))
    c.ellipse(sc(150), sc(176), sc(58), sc(16), (255, 214, 130))
    c.ellipse(sc(150), sc(230), sc(150), sc(90), (255, 226, 160), 0.28)

    # ---- ground shadow + flour spill ----
    c.ellipse(sc(512), sc(918), sc(330), sc(46), (120, 66, 38), 0.45)
    c.ellipse(sc(360), sc(930), sc(150), sc(26), (255, 250, 240), 0.85)
    c.ellipse(sc(690), sc(940), sc(120), sc(20), (255, 250, 240), 0.7)
    for fx, fy, fr in ((300, 952, 16), (428, 962, 12), (610, 956, 14),
                       (742, 946, 10), (520, 970, 11)):
        c.ellipse(sc(fx), sc(fy), sc(fr), sc(fr * 0.45), (255, 252, 244), 0.8)

    # tipped flour sack, bottom right
    c.poly([(sc(796), sc(884)), (sc(922), sc(858)), (sc(946), sc(934)),
            (sc(820), sc(952))], (222, 196, 158))
    c.poly([(sc(796), sc(884)), (sc(922), sc(858)), (sc(930), sc(884)),
            (sc(806), sc(908))], (238, 216, 182))
    c.ellipse(sc(806), sc(922), sc(66), sc(20), (255, 250, 240), 0.95)
    # fallen rolling pin, bottom left
    c.capsule(sc(96), sc(916), sc(268), sc(884), sc(17), (226, 176, 122))
    c.capsule(sc(70), sc(922), sc(104), sc(914), sc(8), (176, 120, 74))
    c.capsule(sc(262), sc(886), sc(298), sc(878), sc(8), (176, 120, 74))

    # ---- robot legs + feet (tiny, straining) ----
    teal = (58, 168, 166)
    teal_dark = (38, 128, 130)
    cream = (250, 246, 236)
    c.capsule(sc(452), sc(806), sc(436), sc(884), sc(26), teal_dark)
    c.capsule(sc(574), sc(806), sc(596), sc(884), sc(26), teal_dark)
    c.ellipse(sc(428), sc(896), sc(58), sc(24), (240, 120, 84))   # shoe L
    c.ellipse(sc(606), sc(896), sc(58), sc(24), (240, 120, 84))   # shoe R
    c.ellipse(sc(428), sc(886), sc(52), sc(16), (248, 146, 104))
    c.ellipse(sc(606), sc(886), sc(52), sc(16), (248, 146, 104))

    # ---- body: round belly, apron ----
    c.ellipse(sc(512), sc(712), sc(168), sc(150), teal)
    c.ellipse(sc(512), sc(724), sc(168), sc(150), teal_dark, 0.0)
    c.ellipse(sc(462), sc(652), sc(96), sc(74), (110, 205, 198), 0.55)
    # apron
    c.poly([(sc(430), sc(636)), (sc(594), sc(636)), (sc(626), sc(812)),
            (sc(398), sc(812))], cream)
    c.poly([(sc(430), sc(636)), (sc(594), sc(636)), (sc(600), sc(676)),
            (sc(424), sc(676))], (240, 232, 214))
    c.rrect(sc(472), sc(742), sc(552), sc(800), sc(14), (240, 232, 214))
    c.circle(sc(512), sc(700), sc(13), (240, 120, 84))  # apron button heart-ish
    # flour dust on apron + body
    for fx, fy, fr in ((452, 700, 26), (566, 716, 20), (500, 790, 30),
                       (408, 760, 18), (616, 770, 16)):
        c.ellipse(sc(fx), sc(fy), sc(fr), sc(fr * 0.6), (255, 252, 244), 0.75)

    # ---- arms raised, trembling under the loaf ----
    c.capsule(sc(392), sc(668), sc(306), sc(448), sc(30), teal)
    c.capsule(sc(632), sc(668), sc(718), sc(448), sc(30), teal)
    c.capsule(sc(392), sc(668), sc(306), sc(448), sc(30), teal_dark, 0.18)
    # oven mitts gripping the loaf underside
    mitt = (240, 120, 84)
    c.ellipse(sc(298), sc(428), sc(46), sc(40), mitt, rot=-0.5)
    c.ellipse(sc(726), sc(428), sc(46), sc(40), mitt, rot=0.5)
    c.ellipse(sc(264), sc(456), sc(22), sc(16), mitt, rot=-0.7)
    c.ellipse(sc(760), sc(456), sc(22), sc(16), mitt, rot=0.7)
    for fx, fy in ((288, 414), (736, 414)):
        c.ellipse(sc(fx), sc(fy), sc(20), sc(12), (255, 252, 244), 0.8)

    # ---- head ----
    c.ellipse(sc(512), sc(500), sc(150), sc(128), (238, 244, 240))
    c.ellipse(sc(512), sc(512), sc(150), sc(128), (210, 224, 220), 0.0)
    c.ellipse(sc(458), sc(446), sc(84), sc(56), (255, 255, 252), 0.8)
    # ear caps / antenna with a flour blob on top
    c.circle(sc(366), sc(506), sc(30), teal)
    c.circle(sc(658), sc(506), sc(30), teal)
    c.circle(sc(366), sc(506), sc(15), (240, 120, 84))
    c.circle(sc(658), sc(506), sc(15), (240, 120, 84))
    # face screen
    c.rrect(sc(404), sc(428), sc(620), sc(574), sc(64), (44, 62, 74))
    c.rrect(sc(404), sc(428), sc(620), sc(500), sc(64), (62, 86, 100), 0.55)
    # eyes: huge, looking up at the loaf, proud sparkle
    for ex in (466, 558):
        c.ellipse(sc(ex), sc(488), sc(30), sc(38), (255, 255, 255))
        c.ellipse(sc(ex), sc(472), sc(17), sc(22), (30, 40, 52))
        c.circle(sc(ex - 6), sc(462), sc(7), (255, 255, 255))
        c.circle(sc(ex + 7), sc(482), sc(4), (255, 255, 255))
    # raised proud brows
    c.arc_band(sc(466), sc(452), sc(34), sc(26), sc(9),
               math.pi * 1.15, math.pi * 1.85, (255, 214, 130))
    c.arc_band(sc(558), sc(452), sc(34), sc(26), sc(9),
               math.pi * 1.15, math.pi * 1.85, (255, 214, 130))
    # open happy mouth
    c.ellipse(sc(512), sc(540), sc(30), sc(24), (255, 150, 130))
    c.ellipse(sc(512), sc(530), sc(30), sc(18), (44, 62, 74))
    c.ellipse(sc(512), sc(550), sc(18), sc(10), (255, 120, 120))
    # rosy cheeks
    c.ellipse(sc(432), sc(536), sc(24), sc(14), (255, 150, 140), 0.85)
    c.ellipse(sc(592), sc(536), sc(24), sc(14), (255, 150, 140), 0.85)
    # flour dust on head
    for fx, fy, fr in ((430, 408, 30), (596, 420, 22), (512, 392, 26),
                       (386, 470, 16), (640, 478, 14)):
        c.ellipse(sc(fx), sc(fy), sc(fr), sc(fr * 0.55), (255, 252, 244), 0.85)

    # ---- chef hat, tilted hard, sliding off under the loaf ----
    hat = (255, 253, 248)
    c.ellipse(sc(340), sc(352), sc(74), sc(56), hat, rot=-0.42)
    c.ellipse(sc(420), sc(322), sc(84), sc(64), hat, rot=-0.42)
    c.ellipse(sc(492), sc(354), sc(60), sc(46), hat, rot=-0.42)
    c.poly([(sc(314), sc(372)), (sc(500), sc(420)), (sc(488), sc(452)),
            (sc(302), sc(404))], (246, 240, 228))
    c.ellipse(sc(408), sc(350), sc(34), sc(18), (255, 252, 244), 0.9, rot=-0.4)

    # ---- THE LOAF: huge, lopsided, sagging to one side ----
    # shadow it casts on the hat/head
    c.ellipse(sc(512), sc(392), sc(290), sc(48), (150, 90, 50), 0.16)
    crust = (206, 128, 58)
    crust_dark = (170, 96, 40)
    crust_lite = (238, 170, 92)
    # main mass: tall proud dome left, droopy tail right
    c.ellipse(sc(424), sc(238), sc(238), sc(168), crust, rot=-0.14)
    c.ellipse(sc(688), sc(300), sc(160), sc(112), crust, rot=0.36)
    c.ellipse(sc(556), sc(274), sc(218), sc(140), crust, rot=-0.04)
    # sagging underside shading
    c.ellipse(sc(516), sc(368), sc(252), sc(52), crust_dark, 0.45, rot=-0.03)
    c.ellipse(sc(702), sc(380), sc(108), sc(42), crust_dark, 0.45, rot=0.3)
    c.arc_band(sc(500), sc(300), sc(300), sc(128), sc(13),
               math.pi * 0.18, math.pi * 0.82, crust_dark, 0.65)
    # golden top light
    c.ellipse(sc(446), sc(172), sc(184), sc(96), crust_lite, 0.85, rot=-0.14)
    c.ellipse(sc(664), sc(258), sc(100), sc(56), crust_lite, 0.7, rot=0.3)
    # the proud "ear" flap curling up off the big side
    c.ellipse(sc(322), sc(116), sc(92), sc(38), crust_dark, rot=-0.55)
    c.ellipse(sc(328), sc(110), sc(80), sc(28), crust_lite, rot=-0.55)
    # score slashes: pale opened cuts
    for sx, sy, sr, rot in ((388, 196, 70, -0.5), (512, 228, 62, -0.45),
                            (628, 282, 50, -0.2)):
        c.ellipse(sc(sx), sc(sy), sc(sr), sc(17), (250, 226, 178), rot=rot)
        c.ellipse(sc(sx), sc(sy - 4), sc(sr * 0.8), sc(9),
                  (255, 240, 204), rot=rot)
    # flour dusting on crust
    for fx, fy, fr in ((296, 250, 32), (466, 146, 26), (606, 216, 22),
                       (736, 336, 20), (400, 322, 24)):
        c.ellipse(sc(fx), sc(fy), sc(fr), sc(fr * 0.5), (255, 250, 238), 0.55)
    # a drip of dough escaping the saggy side
    c.capsule(sc(788), sc(372), sc(796), sc(444), sc(17), (244, 204, 148))
    c.circle(sc(797), sc(458), sc(21), (244, 204, 148))
    c.circle(sc(790), sc(450), sc(7), (255, 236, 196))

    # ---- flour puffs + sparkle of pride ----
    for px_, py_, pr in ((196, 420, 30), (238, 386, 22), (828, 430, 28),
                          (788, 392, 20), (160, 640, 24), (864, 660, 26)):
        c.circle(sc(px_), sc(py_), sc(pr), (255, 252, 244), 0.75)
        c.circle(sc(px_ + pr), sc(py_ + 8), sc(pr * 0.65),
                 (255, 252, 244), 0.6)
    for sx, sy, sr in ((238, 220, 20), (856, 240, 24), (150, 330, 15),
                        (908, 520, 16)):
        c.poly([(sc(sx), sc(sy - sr)), (sc(sx + sr * 0.28), sc(sy - sr * 0.28)),
                (sc(sx + sr), sc(sy)), (sc(sx + sr * 0.28), sc(sy + sr * 0.28)),
                (sc(sx), sc(sy + sr)), (sc(sx - sr * 0.28), sc(sy + sr * 0.28)),
                (sc(sx - sr), sc(sy)), (sc(sx - sr * 0.28), sc(sy - sr * 0.28))],
               (255, 206, 96), 0.95)

    # gentle vignette
    for i in range(26):
        a = 0.012
        inset = i * 6
        c.poly([(0, 0), (W, 0), (W, sc(inset + 6)), (0, sc(inset + 6))],
               (120, 64, 32), a)
        c.poly([(0, H - sc(inset + 6)), (W, H - sc(inset + 6)), (W, H),
                (0, H)], (120, 64, 32), a)


def downsample(c):
    src = c.px
    out = bytearray(OUT * OUT * 3)
    for y in range(OUT):
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        dst = y * OUT * 3
        for x in range(OUT):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            j = dst + 3 * x
            out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[j + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] +
                          src[i1 + 4]) >> 2
            out[j + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] +
                          src[i1 + 5]) >> 2
    return out


def write_png(path, rgb):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)


def main():
    canvas = Canvas()
    draw(canvas)
    rgb = downsample(canvas)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), rgb)


if __name__ == "__main__":
    main()
