#!/usr/bin/env python3
"""Wordless standoff: a robot vacuum duels one stubborn sock at high noon.

Pure standard library. Draws the whole scene procedurally into a pixel
buffer (2x supersampled, then box-downsampled) and writes a PNG.
No text anywhere in the picture -- the comedy is all posture.
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 2  # supersampling factor for smooth edges


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def _blend(self, x, y, color, alpha):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i], self.px[i + 1], self.px[i + 2] = color
            else:
                ia = 1.0 - alpha
                self.px[i] = int(self.px[i] * ia + color[0] * alpha)
                self.px[i + 1] = int(self.px[i + 1] * ia + color[1] * alpha)
                self.px[i + 2] = int(self.px[i + 2] * ia + color[2] * alpha)

    def vgrad(self, y0, y1, top, bottom):
        for y in range(int(y0 * SS), int(y1 * SS)):
            t = (y / SS - y0) / max(1.0, y1 - y0)
            c = mix(top, bottom, min(1.0, max(0.0, t)))
            row = bytes(c) * self.w
            self.px[y * self.w * 3:(y + 1) * self.w * 3] = row

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0 * SS), int(y1 * SS)):
            for x in range(int(x0 * SS), int(x1 * SS)):
                self._blend(x, y, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        x0, x1 = int((cx - rx) * SS), int((cx + rx) * SS)
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for y in range(y0, y1):
            dy = (y / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            span = rx * math.sqrt(1 - dy * dy)
            for x in range(int((cx - span) * SS), int((cx + span) * SS)):
                self._blend(x, y, color, alpha)

    def ring(self, cx, cy, rx, ry, thick, color, alpha=1.0,
             a0=0.0, a1=math.tau):
        x0, x1 = int((cx - rx - thick) * SS), int((cx + rx + thick) * SS)
        y0, y1 = int((cy - ry - thick) * SS), int((cy + ry + thick) * SS)
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx, dy = x / SS - cx, y / SS - cy
                d = math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2)
                if abs(d - 1.0) * min(rx, ry) > thick / 2:
                    continue
                ang = math.atan2(dy / ry, dx / rx) % math.tau
                lo, hi = a0 % math.tau, a1 % math.tau
                inside = lo <= ang <= hi if lo <= hi else (ang >= lo or ang <= hi)
                if inside:
                    self._blend(x, y, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys) * SS), int(max(ys) * SS)):
            py = y / SS
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= py < y2) or (y2 <= py < y1):
                    nodes.append(x1 + (py - y1) / (y2 - y1) * (x2 - x1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                for x in range(int(nodes[i] * SS), int(nodes[i + 1] * SS)):
                    self._blend(x, y, color, alpha)

    def line(self, x0, y0, x1, y1, thick, color, alpha=1.0):
        pad = thick
        for y in range(int((min(y0, y1) - pad) * SS),
                       int((max(y0, y1) + pad) * SS)):
            for x in range(int((min(x0, x1) - pad) * SS),
                           int((max(x0, x1) + pad) * SS)):
                px, py = x / SS, y / SS
                dx, dy = x1 - x0, y1 - y0
                t = ((px - x0) * dx + (py - y0) * dy) / (dx * dx + dy * dy)
                t = min(1.0, max(0.0, t))
                dist = math.hypot(px - (x0 + t * dx), py - (y0 + t * dy))
                if dist <= thick / 2:
                    self._blend(x, y, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def downsample(self):
        out = bytearray(W * H * 3)
        sw = self.w
        for y in range(H):
            for x in range(W):
                o = (y * W + x) * 3
                for ch in range(3):
                    s = 0
                    for dy in range(SS):
                        base = ((y * SS + dy) * sw + x * SS) * 3 + ch
                        for dx in range(SS):
                            s += self.px[base + dx * 3]
                    out[o + ch] = s // (SS * SS)
        return bytes(out)


# ---- palette -------------------------------------------------------------
WALL_TOP, WALL_BOT = (250, 214, 160), (238, 176, 118)
FLOOR_TOP, FLOOR_BOT = (166, 104, 62), (120, 70, 40)
SUN = (255, 236, 170)
RUG_RED, RUG_TEAL, RUG_CREAM = (172, 52, 48), (38, 110, 112), (240, 220, 180)
DARK = (46, 34, 30)
VAC_BODY, VAC_TOP, VAC_BUMPER = (236, 240, 242), (52, 62, 72), (30, 36, 44)
VAC_ACCENT = (240, 120, 40)
SOCK_RED, SOCK_CREAM, SOCK_BLUE = (205, 48, 52), (246, 238, 222), (52, 84, 150)
HAT, HAT_BAND = (140, 92, 52), (92, 56, 32)
DUST = (226, 198, 160)


def draw_room(c):
    c.vgrad(0, 640, WALL_TOP, WALL_BOT)
    c.vgrad(640, H, FLOOR_TOP, FLOOR_BOT)
    # high-noon sun blazing through a round window, dead centre
    c.circle(512, 300, 215, (255, 248, 220))
    c.circle(512, 300, 185, SUN)
    c.circle(512, 300, 150, (255, 222, 120))
    for k in range(12):  # sun rays
        a = k * math.tau / 12 + 0.13
        c.line(512 + 228 * math.cos(a), 300 + 228 * math.sin(a),
               512 + 268 * math.cos(a), 300 + 268 * math.sin(a),
               10, (250, 196, 110), 0.55)
    c.ring(512, 300, 215, 215, 16, (150, 96, 58))
    c.line(512, 88, 512, 512, 12, (150, 96, 58))
    c.line(300, 300, 724, 300, 12, (150, 96, 58))
    # crooked picture frames, knocked askew by the tension
    c.polygon([(70, 120), (215, 100), (225, 250), (80, 268)], (120, 78, 46))
    c.polygon([(88, 136), (200, 120), (207, 234), (96, 250)], (190, 216, 222))
    c.ellipse(150, 205, 42, 26, (110, 160, 110))          # tiny hills
    c.circle(178, 152, 15, (250, 205, 90))
    c.polygon([(812, 108), (952, 128), (940, 262), (800, 240)], (120, 78, 46))
    c.polygon([(828, 126), (936, 142), (926, 244), (818, 226)], (222, 196, 170))
    c.ellipse(878, 190, 34, 40, (200, 150, 120))           # mystery portrait
    c.rect(0, 618, W, 646, (140, 90, 56))                  # skirting board
    for i in range(7):                                     # floor planks
        y = 668 + i * 52
        c.line(0, y, W, y + 14, 4, (96, 56, 32), 0.6)
    for i in range(9):
        x = 60 + i * 118
        c.line(x, 646, x - 46, H, 4, (96, 56, 32), 0.45)


def draw_rug(c):
    c.ellipse(512, 838, 468, 150, (90, 40, 34))            # rug shadow edge
    c.ellipse(512, 826, 468, 150, RUG_RED)
    c.ellipse(512, 826, 408, 122, RUG_CREAM)
    c.ellipse(512, 826, 352, 100, RUG_TEAL)
    c.ellipse(512, 826, 268, 72, RUG_RED)
    c.ellipse(512, 826, 180, 46, RUG_CREAM)
    for k in range(28):                                    # woven diamonds
        a = k * math.tau / 28
        x, y = 512 + 380 * math.cos(a), 826 + 110 * math.sin(a)
        c.polygon([(x, y - 13), (x + 11, y), (x, y + 13), (x - 11, y)],
                  RUG_RED if k % 2 else RUG_TEAL)
    for k in range(41):                                    # fringe
        x = 66 + k * 22.3
        c.line(x, 958, x - 6, 992, 5, RUG_CREAM, 0.9)
        c.line(x, 700, x + 6, 672, 5, RUG_CREAM, 0.55)


def dust_puff(c, cx, cy, r, alpha=0.75):
    for dx, dy, rr in ((-0.55, 0.15, 0.62), (0, -0.25, 0.85),
                       (0.55, 0.12, 0.6), (0.1, 0.3, 0.7)):
        c.circle(cx + dx * r, cy + dy * r, rr * r, DUST, alpha)


def cowboy_hat(c, cx, cy, scale, tilt):
    # brim as a tilted flat ellipse, crown as a squashed dome
    c.ellipse(cx, cy, 92 * scale, 24 * scale, HAT)
    c.ellipse(cx, cy - 4 * scale, 92 * scale, 22 * scale, mix(HAT, (255, 255, 255), 0.12))
    c.polygon([(cx - 52 * scale + tilt, cy - 6 * scale),
               (cx - 40 * scale + tilt, cy - 62 * scale),
               (cx + 40 * scale + tilt, cy - 62 * scale),
               (cx + 52 * scale + tilt, cy - 6 * scale)], HAT)
    c.ellipse(cx + tilt, cy - 62 * scale, 40 * scale, 13 * scale,
              mix(HAT, (0, 0, 0), 0.15))
    c.rect(cx - 50 * scale + tilt, cy - 22 * scale,
           cx + 50 * scale + tilt, cy - 6 * scale, HAT_BAND)


def draw_vacuum(c):
    cx, cy = 300, 756
    c.ellipse(cx + 26, cy + 108, 205, 34, (70, 34, 26), 0.45)   # long shadow
    dust_puff(c, 96, 800, 52, 0.8)                              # kicked-up dust
    dust_puff(c, 140, 848, 38, 0.65)
    # main round body, seen low and wide like a gunslinger's stance
    c.ellipse(cx, cy + 34, 196, 104, VAC_BUMPER)
    c.ellipse(cx, cy + 12, 196, 104, VAC_BODY)
    c.ellipse(cx, cy - 26, 168, 84, mix(VAC_BODY, (255, 255, 255), 0.55))
    c.ring(cx, cy + 12, 196, 104, 7, (170, 182, 190))
    c.ellipse(cx, cy - 44, 104, 46, (206, 216, 222))            # top deck
    c.ellipse(cx - 58, cy - 58, 40, 26, VAC_TOP)                # lidar turret
    c.ellipse(cx - 58, cy - 66, 40, 20, mix(VAC_TOP, (255, 255, 255), 0.25))
    c.circle(cx - 58, cy - 62, 10, VAC_ACCENT)                  # turret eye
    c.circle(cx + 66, cy - 52, 15, VAC_ACCENT)                  # power button
    c.ring(cx + 66, cy - 52, 15, 15, 5, (255, 255, 255))
    # front bumper strip facing the sock, with sensor dots
    c.ring(cx, cy + 16, 188, 98, 20, VAC_BUMPER, 1.0, -0.62, 0.62)
    for a in (-0.42, -0.2, 0.02, 0.24, 0.44):
        c.circle(cx + 188 * math.cos(a), cy + 16 + 98 * math.sin(a),
                 7, (120, 220, 255))
    # angry narrowed eyes on the deck, glaring right at the sock
    for ex in (cx + 6, cx + 62):
        c.ellipse(ex, cy - 18, 21, 13, (255, 255, 255))
        c.circle(ex + 9, cy - 17, 8, DARK)
        c.circle(ex + 12, cy - 20, 3, (255, 255, 255))
    c.line(cx - 18, cy - 40, cx + 28, cy - 28, 11, DARK)        # brows, slanted
    c.line(cx + 84, cy - 40, cx + 40, cy - 28, 11, DARK)
    c.line(cx + 14, cy + 26, cx + 58, cy + 20, 8, DARK)         # grim flat mouth
    # side brush: three bristle arms, one hovering like a gun hand
    bx, by = cx + 168, cy + 84
    for ang, ln in ((-0.55, 78), (0.02, 92), (0.62, 76)):
        ex, ey = bx + ln * math.cos(ang), by + ln * math.sin(ang) * 0.55
        c.line(bx, by, ex, ey, 12, VAC_ACCENT)
        for f in (-0.38, 0.0, 0.38):                            # bristle fingers
            c.line(ex, ey, ex + 34 * math.cos(ang + f),
                   ey + 20 * math.sin(ang + f), 8, VAC_ACCENT)
    c.circle(bx, by, 18, VAC_TOP)
    c.circle(bx, by, 8, VAC_ACCENT)
    for r in (66, 96):                                          # spin arcs
        c.ring(bx, by, r, r * 0.45, 6, (255, 255, 255), 0.55, -0.9, 0.7)
    # a holstered spare brush at its side, cowboy style
    c.polygon([(cx - 176, cy + 30), (cx - 128, cy + 22),
               (cx - 122, cy + 96), (cx - 166, cy + 104)], HAT_BAND)
    c.line(cx - 150, cy + 26, cx - 142, cy - 16, 13, VAC_ACCENT)
    c.circle(cx - 141, cy - 20, 11, VAC_TOP)
    cowboy_hat(c, cx - 96, cy - 96, 0.92, -10)                  # tiny tilted hat
    # sweat bead of pure concentration
    c.ellipse(cx + 118, cy - 74, 10, 15, (130, 205, 255), 0.95)
    c.polygon([(cx + 108, cy - 80), (cx + 128, cy - 80), (cx + 118, cy - 104)],
              (130, 205, 255), 0.95)


def draw_sock(c):
    # one lone sock standing its ground: leg upright, foot planted forward
    c.ellipse(772, 872, 150, 28, (70, 34, 26), 0.45)            # shadow
    dust_puff(c, 880, 846, 34, 0.55)
    body = [(706, 470), (806, 470), (806, 690), (856, 724),
            (884, 772), (876, 830), (820, 856), (700, 856),
            (664, 830), (664, 776), (706, 736)]
    c.polygon(body, SOCK_CREAM)
    # stripes down the leg
    for i, col in enumerate((SOCK_RED, SOCK_BLUE, SOCK_RED, SOCK_BLUE)):
        y = 512 + i * 44
        c.polygon([(706, y), (806, y), (806, y + 24), (706, y + 24)], col)
    c.polygon([(664, 776), (700, 856), (820, 856), (876, 830),
               (884, 772), (856, 724), (806, 690), (806, 736),
               (756, 772), (700, 790)], mix(SOCK_CREAM, SOCK_RED, 0.16))
    # heel patch and toe cap
    c.ellipse(700, 800, 38, 52, SOCK_RED)
    c.ellipse(852, 802, 40, 50, SOCK_BLUE)
    c.polygon([(706, 470), (806, 470), (806, 512), (706, 512)], SOCK_RED)
    for x in range(716, 800, 14):                               # ribbed cuff
        c.line(x, 474, x, 508, 5, mix(SOCK_RED, (0, 0, 0), 0.25))
    # outline
    for i in range(len(body)):
        x1, y1 = body[i]
        x2, y2 = body[(i + 1) % len(body)]
        c.line(x1, y1, x2, y2, 7, DARK)
    # furious face near the cuff, glaring left at the vacuum
    for ex in (728, 776):
        c.ellipse(ex, 566, 19, 23, (255, 255, 255))
        c.circle(ex - 8, 570, 8.5, DARK)
        c.circle(ex - 11, 566, 3, (255, 255, 255))
    c.line(706, 532, 744, 548, 11, DARK)                        # brows
    c.line(798, 532, 762, 548, 11, DARK)
    c.ring(752, 632, 26, 14, 8, DARK, 1.0, 0.25, math.pi - 0.25)  # grimace
    for gx in (736, 752, 768):                                  # gritted teeth
        c.line(gx, 620, gx, 640, 5, DARK)
    c.circle(700, 606, 13, (244, 150, 140), 0.8)                # flushed cheeks
    c.circle(806, 606, 13, (244, 150, 140), 0.8)
    # skinny arms: one hovering over an imaginary holster (dark outline first
    # so the cream limbs read against the cream rug and sock)
    c.line(708, 640, 648, 706, 23, DARK)
    c.line(708, 640, 648, 706, 14, SOCK_CREAM)
    c.circle(642, 712, 20, DARK)
    c.circle(642, 712, 16, SOCK_CREAM)
    for f in (-0.5, -0.15, 0.2, 0.55):                          # twitchy fingers
        c.line(642, 712, 642 + 34 * math.cos(2.6 + f),
               712 + 34 * math.sin(2.6 + f), 11, DARK)
        c.line(642, 712, 642 + 34 * math.cos(2.6 + f),
               712 + 34 * math.sin(2.6 + f), 6, SOCK_CREAM)
    c.line(804, 640, 856, 588, 23, DARK)                         # other arm cocked back
    c.line(804, 640, 856, 588, 14, SOCK_CREAM)
    c.circle(862, 580, 20, DARK)
    c.circle(862, 580, 16, SOCK_CREAM)
    # bandana knot and a very small, very serious hat
    c.polygon([(706, 452), (806, 452), (780, 492), (732, 492)], SOCK_BLUE)
    c.circle(756, 486, 13, mix(SOCK_BLUE, (0, 0, 0), 0.2))
    cowboy_hat(c, 756, 448, 0.78, 8)
    # sweat bead, mirroring its opponent
    c.ellipse(822, 540, 9, 14, (130, 205, 255), 0.95)
    c.polygon([(813, 534), (831, 534), (822, 512)], (130, 205, 255), 0.95)


def draw_tension(c):
    # a potted cactus watches from the corner, western saloon style
    c.polygon([(36, 596), (104, 596), (94, 660), (46, 660)], (176, 84, 52))
    c.rect(32, 584, 108, 602, (150, 66, 42))
    c.ellipse(70, 500, 26, 92, (62, 138, 84))
    c.ellipse(38, 528, 15, 44, (62, 138, 84))
    c.ellipse(104, 512, 15, 52, (62, 138, 84))
    c.line(38, 566, 62, 566, 16, (62, 138, 84))
    c.line(104, 556, 80, 556, 16, (62, 138, 84))
    for sx, sy in ((58, 452), (82, 492), (64, 536), (38, 500), (104, 478)):
        c.line(sx - 7, sy, sx + 7, sy, 4, (240, 240, 210))
    c.circle(70, 408, 13, (244, 120, 150))                       # one brave flower
    c.circle(70, 408, 6, (255, 220, 110))
    # stare-down lines crackling between the two duelists, eye to eye
    for dy, alpha in ((-30, 0.45), (0, 0.9), (30, 0.45)):
        for seg in range(4):
            x0 = 452 + seg * 46
            c.line(x0, 618 + dy, x0 + 27, 618 + dy, 7, (255, 90, 60), alpha)
    c.polygon([(588, 570), (608, 618), (588, 666), (568, 618)], (255, 205, 70))
    c.polygon([(588, 592), (599, 618), (588, 644), (577, 618)], (255, 240, 190))
    # a dust-bunny tumbleweed rolling through the middle of the duel,
    # front and centre where neither duelist dares blink at it
    tx, ty = 548, 824
    c.ellipse(tx + 8, ty + 44, 58, 13, (70, 34, 26), 0.4)
    for k in range(14):
        a = k * math.tau / 14
        c.line(tx, ty, tx + 46 * math.cos(a), ty + 40 * math.sin(a),
               6, (196, 164, 120), 0.95)
        a2 = a + 0.5
        c.line(tx + 24 * math.cos(a), ty + 20 * math.sin(a),
               tx + 52 * math.cos(a2), ty + 44 * math.sin(a2),
               5, (170, 138, 96), 0.9)
    c.circle(tx, ty, 17, (206, 178, 136))
    dust_puff(c, 452, 842, 30, 0.5)
    dust_puff(c, 596, 850, 26, 0.45)
    # motion ticks behind the tumbleweed
    for i, dy in enumerate((-24, 0, 24)):
        c.line(408 - i * 8, ty + dy, 446 - i * 8, ty + dy, 6, DUST, 0.8)


def render():
    c = Canvas(W * SS, H * SS)
    draw_room(c)
    draw_rug(c)
    draw_tension(c)
    draw_vacuum(c)
    draw_sock(c)
    # warm vignette to stage the duel like a western poster
    for y in range(0, H, 4):
        for x in range(0, W, 4):
            d = math.hypot(x - 512, y - 560) / 760.0
            if d > 0.72:
                c.rect(x, y, x + 4, y + 4, (60, 30, 18),
                       min(0.34, (d - 0.72) * 0.85))
    return c.downsample()


def write_png(path, raw):
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    scan = b"".join(b"\x00" + raw[y * W * 3:(y + 1) * W * 3]
                    for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(scan, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    try:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    except OSError:
        out = "entry.png"
    size = write_png(out, render())
    print(f"wrote {out} ({size} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
