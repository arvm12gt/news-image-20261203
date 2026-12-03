#!/usr/bin/env python3
"""Sum up 3 December 2026's world news in one image.

A pure-stdlib program (the grader runs python:3.13-slim, no Pillow, no
fonts, no network): it draws a one-page newspaper front page -- masthead
with the date, a headline result with a data chart, a UTC timeline strip,
a world map with numbered pins, twelve drawn story panels and numbered,
sourced briefs -- into a 1024x1024 PNG and writes it to
$MAKEFUN_OUTPUT_DIR/entry.png (or /output/entry.png).

Everything is deterministic: fixed layout, fixed data, no randomness, no
clock, no network. Two runs produce byte-identical output.

News (all real, reported 3 December 2026 unless noted):
  * India: Lok Sabha passes the Delimitation and Women's Reservation
    Bills, 363 votes in favour; Parliament grows 790 -> 850 seats, a
    third of seats reserved for women (Jagran Josh / Mathrubhumi).
  * Warren Buffett dies at 96 (announced 1 Dec, tributes 3 Dec):
    Berkshire Hathaway $20m in 1965 -> $1.2tn market value; share
    $25 -> $850,000; ~20% a year, double the S&P 500 (Barron's / WSJ).
  * Kim Jong Un in Beijing, first state visit to China in 15 years;
    Xi pledges "steadfast support" (AP).
  * US Senate unanimously passes a bill compelling release of more
    Epstein files; sent to President Trump (AP).
  * Brent crude above $96 a barrel on Strait of Hormuz shipping fears.
  * Sensex -852 to 83,630; Nifty 25,670, a second straight day down.
  * Southern California: life-threatening flash floods and mudslides.
  * Michael Caine dies at 93, two-time Academy Award winner.
  * Oxford Word of the Year 2026: "slopaganda".
  * India-New Zealand 2nd Test drawn; series 0-0; KL Rahul
    Player of the Series.
  * Haiti opens a new public hospital, a triumph over violent gangs.
  * Trump authorises US military aid to Syria.
  * Canadian government networks hit by a suspected AI-enabled
    cyberattack on its foreign-affairs portal.
  * Pentagon: China recently tested a space weapon.
  * Tata Sons approves a Rs 11,500 crore infusion for Air India
    after a Rs 22,238 crore annual loss.
  * Trump urges Congress to approve a $1.5tn military budget.
"""

import math
import os
import struct
import sys
import zlib

# ---------------------------------------------------------------- PNG out

def encode_png(width, height, rgb):
    """Encode raw RGB bytes as a deterministic PNG (filter 0, zlib 6)."""
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + chunk(b"IEND", b"")
    )


# ---------------------------------------------------------------- canvas

SS = 2  # supersample factor: draw at 2048, downsample to 1024


class Canvas:
    def __init__(self, width, height):
        self.w = width
        self.h = height
        self.W = width * SS
        self.H = height * SS
        self.buf = bytearray(self.W * self.H * 3)
        self._disc_cache = {}

    # -- colour ---------------------------------------------------------
    def fill(self, rgb):
        r, g, b = rgb
        row = bytes((r, g, b)) * self.W
        for y in range(self.H):
            off = y * self.W * 3
            self.buf[off:off + self.W * 3] = row

    def _set(self, x, y, rgb):
        if 0 <= x < self.W and 0 <= y < self.H:
            off = (y * self.W + x) * 3
            self.buf[off:off + 3] = bytes(rgb)

    # -- rectangles -----------------------------------------------------
    def rect(self, x, y, w, h, rgb):
        x0 = max(0, int(round(x * SS)))
        y0 = max(0, int(round(y * SS)))
        x1 = min(self.W, int(round((x + w) * SS)))
        y1 = min(self.H, int(round((y + h) * SS)))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(rgb) * (x1 - x0)
        for yy in range(y0, y1):
            off = (yy * self.W + x0) * 3
            self.buf[off:off + (x1 - x0) * 3] = row

    def frame(self, x, y, w, h, rgb, t=1.0):
        self.rect(x, y, w, t, rgb)
        self.rect(x, y + h - t, w, t, rgb)
        self.rect(x, y, t, h, rgb)
        self.rect(x + w - t, y, t, h, rgb)

    # -- discs / circles ------------------------------------------------
    def _disc_spans(self, r):
        """Row spans of a filled disc of radius r (in supersampled px)."""
        r = int(r)
        if r in self._disc_cache:
            return self._disc_cache[r]
        spans = []
        for dy in range(-r, r + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            spans.append((dy, -dx, dx))
        self._disc_cache[r] = spans
        return spans

    def disc(self, cx, cy, r, rgb):
        cx = int(round(cx * SS))
        cy = int(round(cy * SS))
        rr = max(1, int(round(r * SS)))
        rowbytes = bytes(rgb)
        for dy, x0, x1 in self._disc_spans(rr):
            yy = cy + dy
            if 0 <= yy < self.H:
                xa = max(0, cx + x0)
                xb = min(self.W - 1, cx + x1)
                if xb >= xa:
                    off = (yy * self.W + xa) * 3
                    self.buf[off:off + (xb - xa + 1) * 3] = rowbytes * (xb - xa + 1)

    def circle(self, cx, cy, r, rgb, fill=True, t=1.0):
        if fill:
            self.disc(cx, cy, r, rgb)
            return
        # ring: draw as many thin discs along the circumference
        steps = max(24, int(2 * math.pi * r))
        for i in range(steps):
            a = 2 * math.pi * i / steps
            self.disc(cx + r * math.cos(a), cy + r * math.sin(a), t / 2, rgb)

    # -- lines ----------------------------------------------------------
    def line(self, x0, y0, x1, y1, rgb, t=1.0):
        """Thick line with round caps, drawn as stamped discs."""
        dx = x1 - x0
        dy = y1 - y0
        length = math.hypot(dx, dy)
        if length < 0.001:
            self.disc(x0, y0, t / 2, rgb)
            return
        step = max(0.35, t / 3.0)
        n = int(length / step) + 1
        for i in range(n + 1):
            f = i / n
            self.disc(x0 + dx * f, y0 + dy * f, t / 2, rgb)

    def polyline(self, pts, rgb, t=1.0, close=False):
        if len(pts) < 2:
            return
        for a, b in zip(pts, pts[1:]):
            self.line(a[0], a[1], b[0], b[1], rgb, t)
        if close:
            self.line(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], rgb, t)

    def arc_pts(self, cx, cy, rx, ry, a0, a1, n=24):
        pts = []
        for i in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * i / n)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
        return pts

    # -- polygons -------------------------------------------------------
    def polygon(self, pts, rgb):
        """Scanline fill of a polygon given in page coordinates."""
        sp = [(x * SS, y * SS) for x, y in pts]
        if len(sp) < 3:
            return
        ys = [p[1] for p in sp]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.H - 1, int(math.ceil(max(ys))))
        rowbytes = bytes(rgb)
        n = len(sp)
        for yy in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x0, y0p = sp[i]
                x1, y1p = sp[(i + 1) % n]
                if (y0p <= yy < y1p) or (y1p <= yy < y0p):
                    if y1p != y0p:
                        xs.append(x0 + (yy - y0p) * (x1 - x0) / (y1p - y0p))
            if not xs:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = max(0, int(math.ceil(xs[k])))
                xb = min(self.W - 1, int(math.floor(xs[k + 1])))
                if xb >= xa:
                    off = (yy * self.W + xa) * 3
                    self.buf[off:off + (xb - xa + 1) * 3] = rowbytes * (xb - xa + 1)

    # -- output ---------------------------------------------------------
    def to_rgb(self):
        """Downsample SSx to the final size with a 2x2 box average."""
        out = bytearray(self.w * self.h * 3)
        W = self.W
        buf = self.buf
        for y in range(self.h):
            r0 = (y * 2) * W * 3
            r1 = r0 + W * 3
            o = y * self.w * 3
            for x in range(self.w):
                i0 = r0 + x * 6
                i1 = r1 + x * 6
                out[o] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
                out[o + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
                out[o + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
                o += 3
        return bytes(out)


# ---------------------------------------------------------------- font
# A single-stroke sans font drawn from scratch: glyphs are polylines on a
# 10-unit cap-height grid (baseline y=10, top y=0, descenders to y=13).
# "arc" entries expand to polyline arcs (angles in degrees, y pointing
# down, so 0 deg is +x and 90 deg is straight down).

def _arc(cx, cy, rx, ry, a0, a1, n=20):
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + (a1 - a0) * i / n)
        pts.append((round(cx + rx * math.cos(a), 2), round(cy + ry * math.sin(a), 2)))
    return pts


def _glyph(strokes):
    out = []
    for s in strokes:
        if len(s) == 1 and isinstance(s[0], tuple) and s[0][0] == "arc":
            _, cx, cy, rx, ry, a0, a1 = s[0]
            out.append(_arc(cx, cy, rx, ry, a0, a1))
        else:
            out.append(s)
    return out


# Each entry: (advance_width, [strokes])
FONT = {
    "A": (10, _glyph([[(0, 10), (5, 0), (10, 10)], [(2.8, 6.5), (7.2, 6.5)]])),
    "B": (10, _glyph([[(1, 0), (1, 10)], [(1, 0), (6.5, 0), (8.5, 2), (8.5, 4), (6.5, 5.5), (1, 5.5)],
                      [(1, 5.5), (7, 5.5), (9, 7.5), (9, 9), (7, 10), (1, 10)]])),
    "C": (10, _glyph([[("arc", 5, 5, 4.5, 5, 50, 310)]])),
    "D": (10, _glyph([[(1, 0), (1, 10)], [(1, 0), (6, 0), (9, 2.5), (9, 7.5), (6, 10), (1, 10)]])),
    "E": (10, _glyph([[(1, 0), (1, 10)], [(1, 0), (8, 0)], [(1, 5), (6.5, 5)], [(1, 10), (8, 10)]])),
    "F": (10, _glyph([[(1, 0), (1, 10)], [(1, 0), (8, 0)], [(1, 5), (6.5, 5)]])),
    "G": (10, _glyph([[("arc", 5, 5, 4.5, 5, 45, 315)], [(6.5, 5), (9.5, 5), (9.5, 7.5)]])),
    "H": (10, _glyph([[(1, 0), (1, 10)], [(9, 0), (9, 10)], [(1, 5), (9, 5)]])),
    "I": (10, _glyph([[(5, 0), (5, 10)], [(2.5, 0), (7.5, 0)], [(2.5, 10), (7.5, 10)]])),
    "J": (10, _glyph([[(7, 0), (7, 9), (5, 10), (2.5, 9), (1.5, 7)]])),
    "K": (10, _glyph([[(1, 0), (1, 10)], [(8.5, 0), (1, 5)], [(3.5, 6), (9, 10)]])),
    "L": (10, _glyph([[(1, 0), (1, 10)], [(1, 10), (8.5, 10)]])),
    "M": (11, _glyph([[(1, 10), (1, 0), (5.5, 6), (10, 0), (10, 10)]])),
    "N": (10, _glyph([[(1, 10), (1, 0), (9, 10), (9, 0)]])),
    "O": (11, _glyph([[("arc", 5, 5, 4.5, 5, 0, 360)]])),
    "P": (10, _glyph([[(1, 0), (1, 10)], [(1, 0), (6.5, 0), (9, 2), (9, 4), (6.5, 5.5), (1, 5.5)]])),
    "Q": (11, _glyph([[("arc", 5, 5, 4.5, 5, 0, 360)], [(6.5, 7), (10, 10.5)]])),
    "R": (10, _glyph([[(1, 0), (1, 10)], [(1, 0), (6.5, 0), (9, 2), (9, 4), (6.5, 5.5), (1, 5.5)],
                      [(4, 5.5), (9, 10)]])),
    "S": (10, _glyph([[(8, 1.5), (6, 0), (3, 0), (1, 2), (1, 4), (3, 5.5), (7, 5.5), (9, 7), (9, 9), (7, 10), (4, 10), (1.5, 8.5)]])),
    "T": (10, _glyph([[(5, 0), (5, 10)], [(1, 0), (9, 0)]])),
    "U": (10, _glyph([[(1, 0), (1, 7.5), (3, 10), (7, 10), (9, 7.5), (9, 0)]])),
    "V": (10, _glyph([[(1, 0), (5, 10), (9, 0)]])),
    "W": (12, _glyph([[(1, 0), (2.5, 10), (6, 4), (9.5, 10), (11, 0)]])),
    "X": (10, _glyph([[(1, 0), (9, 10)], [(9, 0), (1, 10)]])),
    "Y": (10, _glyph([[(1, 0), (5, 5), (9, 0)], [(5, 5), (5, 10)]])),
    "Z": (10, _glyph([[(1, 0), (9, 0), (1, 10), (9, 10)]])),
    "a": (10, _glyph([[("arc", 5.5, 7, 3.5, 3, 0, 360)], [(9, 4), (9, 10)]])),
    "b": (10, _glyph([[(1, 0), (1, 10)], [("arc", 5.5, 7, 3.5, 3, 0, 360)]])),
    "c": (10, _glyph([[("arc", 5, 7, 4, 3, 45, 315)]])),
    "d": (10, _glyph([[("arc", 5, 7, 3.5, 3, 0, 360)], [(8.5, 0), (8.5, 10)]])),
    "e": (10, _glyph([[(1, 7), (9, 7)], [("arc", 5, 7, 3.8, 3, 20, 340)]])),
    "f": (8, _glyph([[(6, 10), (6, 2), (4, 0), (7, 0)], [(3, 4.5), (7.5, 4.5)]])),
    "g": (10, _glyph([[("arc", 5, 7, 3.5, 3, 0, 360)], [(8.5, 7), (8.5, 12), (6, 13.5), (3.5, 13)]])),
    "h": (10, _glyph([[(1, 0), (1, 10)], [(1, 7), (3, 4.5), (6, 4), (8, 5), (8, 10)]])),
    "i": (5, _glyph([[(2.5, 4), (2.5, 10)], [(2.5, 1.2), (2.5, 1.3)]])),
    "j": (6, _glyph([[(4, 4), (4, 12), (2.5, 13), (1, 12)], [(4, 1.2), (4, 1.3)]])),
    "k": (10, _glyph([[(1, 0), (1, 10)], [(8, 4), (1, 7)], [(3.5, 8), (8.5, 10)]])),
    "l": (5, _glyph([[(2.5, 0), (2.5, 10)]])),
    "m": (12, _glyph([[(1, 10), (1, 4.5), (3, 4), (4.5, 5), (4.5, 10)],
                      [(4.5, 5), (6.5, 4), (8.5, 5), (8.5, 10)], [(8.5, 5), (10, 4), (11, 5), (11, 10)]])),
    "n": (10, _glyph([[(1, 4), (1, 10)], [(1, 4), (3.5, 4), (6, 5.5), (6, 10)], [(6, 5.5), (8, 4.5), (9, 5), (9, 10)]])),
    "o": (10, _glyph([[("arc", 5, 7, 3.8, 3, 0, 360)]])),
    "p": (10, _glyph([[(1, 4), (1, 13)], [("arc", 5, 7, 3.5, 3, 0, 360)]])),
    "q": (10, _glyph([[("arc", 5, 7, 3.5, 3, 0, 360)], [(8.5, 4), (8.5, 13)]])),
    "r": (8, _glyph([[(1, 4), (1, 10)], [(1, 4), (3, 4), (5.5, 5), (5.5, 6.5)]])),
    "s": (9, _glyph([[(7.5, 5), (5.5, 4), (3.5, 4), (2, 5.5), (2, 7), (3.5, 8.5), (6, 8.5), (7.5, 10)]])),
    "t": (8, _glyph([[(4, 4), (4, 10), (6, 10)], [(2, 6.5), (7, 6.5)]])),
    "u": (10, _glyph([[(1, 4), (1, 8), (3, 10), (6, 10), (8, 8), (8, 4)]])),
    "v": (10, _glyph([[(1, 4), (4.5, 10), (8, 4)]])),
    "w": (12, _glyph([[(1, 4), (2.5, 10), (5.5, 5.5), (8.5, 10), (11, 4)]])),
    "x": (10, _glyph([[(1, 4), (8, 10)], [(8, 4), (1, 10)]])),
    "y": (10, _glyph([[(1, 4), (4.5, 10), (8, 4)], [(4.5, 10), (4.5, 12), (2.5, 13)]])),
    "z": (10, _glyph([[(1, 4), (8, 4), (1, 10), (8, 10)]])),
    "0": (11, _glyph([[("arc", 5, 5, 4.2, 5, 0, 360)], [(3, 8), (7, 2)]])),
    "1": (10, _glyph([[(6, 0), (6, 10)], [(3, 2.5), (6, 0)], [(3.5, 10), (8.5, 10)]])),
    "2": (10, _glyph([[(2, 3), (3.5, 0.5), (6.5, 0.5), (8, 2.5), (8, 4), (1, 10), (9, 10)]])),
    "3": (10, _glyph([[(1.5, 0), (6, 0), (8, 2), (8, 4), (6, 5.5), (1.5, 5.5)],
                      [(6, 5.5), (8, 7), (8, 9), (6, 10), (1.5, 10)]])),
    "4": (10, _glyph([[(7.5, 0), (1, 7), (9, 7)], [(7.5, 0), (7.5, 10)]])),
    "5": (10, _glyph([[(8, 0), (1.5, 0), (1.5, 4.5), (5, 4.5), (8, 6.5), (8, 8.5), (6, 10), (2, 10)]])),
    "6": (10, _glyph([[("arc", 5, 7, 3.8, 3, 0, 360)], [(1.5, 7), (2, 3), (4, 0.5), (7, 0.5)]])),
    "7": (10, _glyph([[(1, 0), (9, 0), (4.5, 10)]])),
    "8": (10, _glyph([[("arc", 5, 2.8, 3.5, 2.8, 0, 360)], [("arc", 5, 7.5, 4, 2.5, 0, 360)]])),
    "9": (10, _glyph([[("arc", 5, 3, 3.8, 3, 0, 360)], [(8.5, 3), (8, 7), (6, 10), (3, 10)]])),
    " ": (5, []),
    ".": (5, _glyph([[(2.5, 9.4), (2.5, 9.5)]])),
    ",": (5, _glyph([[(2.5, 9.4), (2.5, 9.5)], [(2.5, 10), (1.5, 12)]])),
    ":": (5, _glyph([[(2.5, 3.9), (2.5, 4)], [(2.5, 8.9), (2.5, 9)]])),
    ";": (5, _glyph([[(2.5, 3.9), (2.5, 4)], [(2.5, 8.9), (2.5, 9)], [(2.5, 9.5), (1.5, 12)]])),
    "!": (5, _glyph([[(2.5, 0), (2.5, 7)], [(2.5, 9.4), (2.5, 9.5)]])),
    "?": (9, _glyph([[(2, 2), (3, 0), (6, 0), (8, 1.5), (8, 3.5), (6, 5), (4.5, 6), (4.5, 7.5)],
                     [(4.5, 9.4), (4.5, 9.5)]])),
    "'": (4, _glyph([[(2.5, 0), (1.5, 3)]])),
    '"': (8, _glyph([[(2.5, 0), (1.5, 3)], [(6.5, 0), (5.5, 3)]])),
    "(": (6, _glyph([[(5, 0), (2, 2.5), (2, 7.5), (5, 10)]])),
    ")": (6, _glyph([[(1, 0), (4, 2.5), (4, 7.5), (1, 10)]])),
    "-": (8, _glyph([[(1, 5.5), (7, 5.5)]])),
    "%": (12, _glyph([[(2, 0.5), (10, 9.5)], [("arc", 3, 2.5, 1.9, 1.9, 0, 360)],
                      [("arc", 9, 7.5, 1.9, 1.9, 0, 360)]])),
    "/": (8, _glyph([[(2, 10), (6, 0)]])),
    "+": (10, _glyph([[(5, 2), (5, 8)], [(2, 5), (8, 5)]])),
    "=": (10, _glyph([[(1.5, 4), (8.5, 4)], [(1.5, 7), (8.5, 7)]])),
    "$": (10, _glyph([[(8, 2.5), (6, 1), (3.5, 1), (2, 2.5), (2, 4), (4, 5.5), (6.5, 5.5), (8, 7), (8, 8.5), (6, 9.5), (3.5, 9.5), (2, 8)],
                      [(5, 0), (5, 10)]])),
    "*": (9, _glyph([[(4.5, 1), (4.5, 9)], [(1, 3), (8, 7)], [(8, 3), (1, 7)]])),
    "#": (11, _glyph([[(3.5, 0), (2.5, 10)], [(7.5, 0), (6.5, 10)], [(1, 3.5), (10, 3.5)], [(1, 6.5), (10, 6.5)]])),
    "@": (11, _glyph([[("arc", 5.5, 5, 4.5, 5, 0, 360)], [("arc", 5.5, 5, 2, 2.5, 40, 320)], [(8, 7), (8, 10), (5.5, 10)]])),
    "<": (9, _glyph([[(8, 0.5), (2, 5), (8, 9.5)]])),
    ">": (9, _glyph([[(1, 0.5), (7, 5), (1, 9.5)]])),
    "_": (10, _glyph([[(1, 11), (9, 11)]])),
    "&": (11, _glyph([[(8, 0.5), (6, 1.5), (3, 3), (2.5, 5), (4, 6.5), (7, 6), (8, 4)],
                      [(5, 6), (2, 10), (6, 10)]])),
    "—": (12, _glyph([[(1, 5.5), (11, 5.5)]])),
    "·": (5, _glyph([[(2.5, 5.4), (2.5, 5.5)]])),
    "°": (7, _glyph([[("arc", 3.5, 2, 2, 2, 0, 360)]])),
    "•": (7, _glyph([[(3.5, 5.4), (3.5, 5.5)]])),
    "–": (10, _glyph([[(1, 5.5), (9, 5.5)]])),
    "→": (11, _glyph([[(1, 5), (9, 5)], [(6.5, 2.5), (9, 5), (6.5, 7.5)]])),
}


XSCALE = 0.82  # horizontal squeeze: the grid is square, real sans is narrower


def text_width(text, size):
    """Width in page px of `text` at cap-height `size`."""
    unit = size / 10.0 * XSCALE
    total = 0.0
    for ch in text:
        adv, _ = FONT.get(ch, FONT["?"])
        total += adv * unit
    return total


def draw_text(cv, x, y, text, size, rgb, tracking=0.0):
    """Draw text with top-left at (x, y); `size` is the cap height in px."""
    unit = size / 10.0
    ux = unit * XSCALE
    thick = max(1.0, size * 0.16)
    cx = x
    for ch in text:
        adv, strokes = FONT.get(ch, FONT["?"])
        for stroke in strokes:
            pts = [(cx + px * ux, y + py * unit) for px, py in stroke]
            if len(pts) == 1:
                cv.disc(pts[0][0], pts[0][1], thick * 0.75, rgb)
            else:
                cv.polyline(pts, rgb, thick)
        cx += adv * ux + tracking
    return cx


def wrap_text(text, size, max_w):
    """Greedy word wrap; returns a list of lines."""
    words = text.split(" ")
    lines = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_width(trial, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def draw_para(cv, x, y, text, size, rgb, max_w, leading=None):
    """Draw a wrapped paragraph; returns the y below it."""
    leading = leading if leading is not None else size * 1.45
    for line in wrap_text(text, size, max_w):
        draw_text(cv, x, y, line, size, rgb)
        y += leading
    return y


# ---------------------------------------------------------------- palette

PAPER = (247, 243, 232)
INK = (26, 26, 26)
RED = (179, 38, 30)
NAVY = (31, 58, 95)
OCHRE = (196, 128, 34)
TEAL = (27, 105, 105)
SLATE = (96, 102, 110)
PANEL = (252, 250, 244)
PANEL2 = (238, 232, 216)
SKY = (196, 216, 232)
SEA = (64, 120, 160)
GREEN = (46, 110, 62)
WHITE = (255, 255, 255)


def panel(cv, x, y, w, h, bg=PANEL):
    cv.rect(x, y, w, h, bg)
    cv.frame(x, y, w, h, INK, 1.2)


def kicker(cv, x, y, text, size, rgb=RED):
    draw_text(cv, x, y, text, size, rgb)


def bar_chart(cv, x, y, w, h, bars, vmax, unit_label=""):
    """Vertical bars: bars = [(label, value, rgb), ...]."""
    n = len(bars)
    bw = w / n
    base = y + h - 16
    for i, (label, value, rgb) in enumerate(bars):
        bh = max(3.0, (h - 34) * value / vmax)
        bx = x + i * bw + bw * 0.18
        cv.rect(bx, base - bh, bw * 0.64, bh, rgb)
        draw_text(cv, bx - 2, base - bh - 15, str(value), 12, INK)
        draw_text(cv, bx - 2, base + 3, label, 11, SLATE)
    cv.line(x, base, x + w, base, INK, 1.2)
    if unit_label:
        draw_text(cv, x, y - 1, unit_label, 10, SLATE)


def donut(cv, cx, cy, r, frac, rgb, bg_rgb=PANEL2):
    cv.circle(cx, cy, r, bg_rgb)
    steps = 64
    for i in range(int(steps * frac) + 1):
        a = -math.pi / 2 + 2 * math.pi * i / steps
        cv.disc(cx + (r - 3) * math.cos(a), cy + (r - 3) * math.sin(a), 3.2, rgb)
    cv.circle(cx, cy, r - 7, PAPER)


# ---------------------------------------------------------------- scenes

def scene_parliament(cv, x, y, w, h):
    cv.rect(x, y, w, h, SKY)
    # sun + clouds
    cv.circle(x + w - 26, y + 22, 12, (240, 200, 90))
    cv.rect(x + 12, y + 18, 46, 9, WHITE)
    cv.rect(x + 26, y + 26, 54, 9, WHITE)
    # main block
    bx, by = x + w * 0.10, y + h * 0.52
    bw, bh = w * 0.80, h * 0.30
    cv.rect(bx, by, bw, bh, (236, 224, 196))
    # central dome
    cx = x + w / 2
    cv.polygon(cv.arc_pts(cx, by, w * 0.13, h * 0.30, 180, 360, 20), (196, 84, 60))
    cv.rect(cx - 3, by - h * 0.36, 6, h * 0.10, OCHRE)
    cv.circle(cx, by - h * 0.38, 3, OCHRE)
    # columns
    for i in range(6):
        colx = bx + bw * (0.08 + i * 0.168)
        cv.rect(colx, by + 4, w * 0.035, bh - 8, (250, 244, 224))
    # steps + base
    cv.rect(bx - 8, by + bh, bw + 16, 5, (210, 196, 164))
    cv.rect(bx - 14, by + bh + 5, bw + 28, 5, (190, 176, 144))
    # flags
    for fx in (x + 8, x + w - 12):
        cv.line(fx, y + h * 0.42, fx, y + h * 0.62, INK, 1.5)
        cv.polygon([(fx, y + h * 0.42), (fx + 14, y + h * 0.45), (fx, y + h * 0.48)], RED)
    # lawn
    cv.rect(x, y + h * 0.88, w, h * 0.12, (110, 160, 90))


def scene_gate(cv, x, y, w, h):
    """A red ceremonial gate (Beijing)."""
    cv.rect(x, y, w, h, (232, 214, 180))
    cv.circle(x + w - 22, y + 18, 10, (240, 200, 90))
    # gate body
    gx, gy, gw, gh = x + w * 0.14, y + h * 0.42, w * 0.72, h * 0.42
    cv.rect(gx, gy, gw, gh, (178, 44, 34))
    # roof: two tiers
    cv.polygon([(gx - 10, gy), (gx + gw / 2, gy - h * 0.20), (gx + gw + 10, gy)], (222, 160, 60))
    cv.polygon([(gx - 4, gy - h * 0.16), (gx + gw / 2, gy - h * 0.30), (gx + gw + 4, gy - h * 0.16)], (196, 120, 40))
    cv.rect(gx + gw / 2 - 2, gy - h * 0.40, 4, h * 0.12, OCHRE)
    # door + columns
    cv.rect(gx + gw * 0.42, gy + gh * 0.35, gw * 0.16, gh * 0.65, (90, 30, 24))
    for i in range(4):
        colx = gx + gw * (0.08 + i * 0.24)
        cv.rect(colx, gy + 4, gw * 0.07, gh - 8, (240, 220, 190))
    # wall + ground
    cv.rect(x, y + h * 0.86, w, h * 0.14, (150, 150, 140))
    cv.rect(x, gy + gh, w, 4, (150, 150, 140))


def scene_capitol(cv, x, y, w, h):
    cv.rect(x, y, w, h, SKY)
    cx = x + w / 2
    by = y + h * 0.55
    # dome
    cv.polygon(cv.arc_pts(cx, by, w * 0.30, h * 0.42, 180, 360, 20), (236, 232, 220))
    cv.rect(cx - 2, by - h * 0.48, 4, h * 0.10, INK)
    cv.circle(cx, by - h * 0.50, 3, OCHRE)
    # wings
    cv.rect(x + w * 0.06, by, w * 0.88, h * 0.26, (236, 232, 220))
    cv.rect(x + w * 0.06, by + h * 0.26, w * 0.88, 4, (200, 194, 180))
    for i in range(7):
        colx = x + w * (0.10 + i * 0.12)
        cv.rect(colx, by + 3, w * 0.05, h * 0.22, (250, 246, 236))
    cv.rect(x, y + h * 0.86, w, h * 0.14, (110, 160, 90))


def scene_tanker(cv, x, y, w, h):
    cv.rect(x, y, w, h, SKY)
    cv.circle(x + w - 18, y + 14, 9, (240, 200, 90))
    # sea
    cv.rect(x, y + h * 0.62, w, h * 0.38, SEA)
    cv.polyline([(x + 4, y + h * 0.70), (x + w * 0.3, y + h * 0.66), (x + w * 0.6, y + h * 0.71), (x + w - 4, y + h * 0.67)], WHITE, 2)
    cv.polyline([(x + 4, y + h * 0.82), (x + w * 0.3, y + h * 0.78), (x + w * 0.6, y + h * 0.83), (x + w - 4, y + h * 0.79)], WHITE, 2)
    # hull
    hx, hy = x + w * 0.08, y + h * 0.42
    cv.polygon([(hx, hy), (hx + w * 0.84, hy), (hx + w * 0.78, hy + h * 0.20), (hx + w * 0.06, hy + h * 0.20)], RED)
    # containers
    for i in range(4):
        cv.rect(hx + w * (0.10 + i * 0.17), hy - h * 0.16, w * 0.14, h * 0.16,
               (OCHRE, NAVY, TEAL, GREEN)[i])
    # funnel
    cv.rect(hx + w * 0.74, hy - h * 0.24, w * 0.08, h * 0.24, INK)
    # strait marker
    cv.line(x + w * 0.5, y + h * 0.62, x + w * 0.5, y + h * 0.30, RED, 1.5)


def scene_market_down(cv, x, y, w, h):
    cv.rect(x, y, w, h, PANEL2)
    ox, oy = x + w * 0.12, y + h * 0.80
    # axes
    cv.line(ox, y + h * 0.12, ox, oy, INK, 1.2)
    cv.line(ox, oy, x + w * 0.92, oy, INK, 1.2)
    pts = [(ox + w * 0.05, y + h * 0.22), (ox + w * 0.22, y + h * 0.30),
           (ox + w * 0.38, y + h * 0.28), (ox + w * 0.55, y + h * 0.48),
           (ox + w * 0.72, y + h * 0.62), (ox + w * 0.82, y + h * 0.72)]
    cv.polyline(pts, RED, 3)
    ex, ey = pts[-1]
    cv.polygon([(ex, ey), (ex - 8, ey - 2), (ex - 2, ey + 7)], RED)


def scene_flood(cv, x, y, w, h):
    cv.rect(x, y, w, h, (150, 170, 190))
    # rain
    for i in range(8):
        rx = x + w * (0.08 + i * 0.11)
        cv.line(rx, y + 4, rx - 4, y + 16, (220, 230, 240), 1.2)
    # house
    hx, hy = x + w * 0.30, y + h * 0.30
    cv.polygon([(hx - 6, hy), (hx + w * 0.20, hy - h * 0.18), (hx + w * 0.40 + 6, hy)], RED)
    cv.rect(hx, hy, w * 0.40, h * 0.30, (236, 224, 196))
    cv.rect(hx + w * 0.16, hy + h * 0.14, w * 0.08, h * 0.16, NAVY)
    # water
    cv.rect(x, y + h * 0.62, w, h * 0.38, SEA)
    for wy in (0.68, 0.78, 0.88):
        cv.polyline([(x + 4, y + h * wy), (x + w * 0.3, y + h * (wy - 0.02)),
                     (x + w * 0.6, y + h * (wy + 0.01)), (x + w - 4, y + h * (wy - 0.01))], WHITE, 2)


def scene_clapper(cv, x, y, w, h):
    cv.rect(x, y, w, h, (60, 58, 66))
    # board
    bx, by, bw, bh = x + w * 0.14, y + h * 0.30, w * 0.72, h * 0.46
    cv.rect(bx, by, bw, bh, (250, 246, 236))
    # clapper stripes
    for i in range(4):
        sx = bx + i * bw / 4
        cv.polygon([(sx, by - h * 0.14), (sx + bw / 8, by - h * 0.14),
                    (sx + bw / 8 - bw / 16, by), (sx - bw / 16, by)], INK if i % 2 == 0 else WHITE)
    cv.rect(bx, by - h * 0.14, bw, h * 0.02, INK)
    # lens
    cv.circle(bx + bw / 2, by + bh * 0.55, h * 0.13, NAVY)
    cv.circle(bx + bw / 2, by + bh * 0.55, h * 0.07, (140, 190, 220))
    cv.circle(bx + bw / 2, by + bh * 0.55, h * 0.03, WHITE)


def scene_phone(cv, x, y, w, h):
    cv.rect(x, y, w, h, (220, 210, 235))
    px, py, pw, ph = x + w * 0.28, y + h * 0.10, w * 0.44, h * 0.80
    cv.rect(px, py, pw, ph, INK)
    cv.rect(px + 3, py + 5, pw - 6, ph - 10, (250, 250, 245))
    # feed lines
    for i in range(4):
        ly = py + 12 + i * (ph - 24) / 4
        cv.rect(px + 7, ly, pw - 14, 3, (180, 180, 175))
    # warning triangle
    tx, ty = px + pw / 2, py + ph * 0.42
    cv.polygon([(tx, ty - 7), (tx + 8, ty + 6), (tx - 8, ty + 6)], RED)
    draw_text(cv, tx - 2, ty - 2, "!", 10, WHITE)


def scene_hospital(cv, x, y, w, h):
    cv.rect(x, y, w, h, SKY)
    hx, hy, hw, hh = x + w * 0.18, y + h * 0.28, w * 0.64, h * 0.52
    cv.rect(hx, hy, hw, hh, WHITE)
    cv.rect(hx + hw * 0.10, hy + hh * 0.18, hw * 0.22, hh * 0.28, (170, 200, 225))
    cv.rect(hx + hw * 0.68, hy + hh * 0.18, hw * 0.22, hh * 0.28, (170, 200, 225))
    cv.rect(hx + hw * 0.42, hy + hh * 0.55, hw * 0.16, hh * 0.45, NAVY)
    # cross sign
    cx, cy = hx + hw / 2, hy - h * 0.10
    cv.rect(cx - 9, cy - 4, 18, 8, RED)
    cv.rect(cx - 4, cy - 9, 8, 18, RED)
    cv.rect(x, y + h * 0.84, w, h * 0.16, (110, 160, 90))


def scene_plane(cv, x, y, w, h):
    cv.rect(x, y, w, h, SKY)
    cv.rect(x + 8, y + 12, 30, 6, WHITE)
    cv.rect(x + 18, y + 20, 36, 6, WHITE)
    # fuselage
    cx, cy = x + w / 2, y + h / 2
    cv.polygon([(cx - w * 0.38, cy), (cx + w * 0.28, cy - h * 0.10),
                (cx + w * 0.42, cy), (cx + w * 0.28, cy + h * 0.10)], (240, 240, 235))
    # wing + tail
    cv.polygon([(cx - w * 0.05, cy), (cx + w * 0.08, cy + h * 0.26), (cx + w * 0.16, cy + h * 0.26), (cx + w * 0.12, cy)], NAVY)
    cv.polygon([(cx - w * 0.34, cy - h * 0.02), (cx - w * 0.30, cy - h * 0.20), (cx - w * 0.22, cy - h * 0.20), (cx - w * 0.24, cy)], NAVY)
    # windows
    for i in range(4):
        cv.disc(cx - w * 0.20 + i * w * 0.10, cy - h * 0.02, 1.6, NAVY)


def scene_laptop(cv, x, y, w, h):
    cv.rect(x, y, w, h, (225, 225, 220))
    sx, sy, sw, sh = x + w * 0.20, y + h * 0.16, w * 0.60, h * 0.52
    cv.rect(sx, sy, sw, sh, INK)
    cv.rect(sx + 3, sy + 3, sw - 6, sh - 6, (30, 60, 90))
    # warning
    tx, ty = sx + sw / 2, sy + sh * 0.42
    cv.polygon([(tx, ty - 8), (tx + 9, ty + 7), (tx - 9, ty + 7)], (240, 200, 40))
    draw_text(cv, tx - 2, ty - 3, "!", 10, INK)
    cv.rect(sx - 6, sy + sh, sw + 12, 4, (160, 160, 155))
    cv.rect(x, y + h * 0.84, w, h * 0.16, (200, 195, 185))


def scene_satellite(cv, x, y, w, h):
    cv.rect(x, y, w, h, (24, 30, 48))
    # stars
    for sx, sy in ((0.12, 0.18), (0.85, 0.14), (0.78, 0.82), (0.15, 0.78), (0.55, 0.10), (0.92, 0.55)):
        cv.disc(x + w * sx, y + h * sy, 1.4, WHITE)
    cx, cy = x + w / 2, y + h / 2
    # panels
    cv.polygon([(cx - w * 0.42, cy - h * 0.08), (cx - w * 0.14, cy - h * 0.16),
                (cx - w * 0.14, cy + h * 0.06), (cx - w * 0.42, cy + h * 0.12)], NAVY)
    cv.polygon([(cx + w * 0.14, cy - h * 0.16), (cx + w * 0.42, cy - h * 0.08),
                (cx + w * 0.42, cy + h * 0.12), (cx + w * 0.14, cy + h * 0.06)], NAVY)
    # body
    cv.rect(cx - w * 0.13, cy - h * 0.14, w * 0.26, h * 0.28, OCHRE)
    cv.circle(cx, cy, h * 0.06, RED)
    # dish
    cv.polyline([(cx, cy + h * 0.14), (cx + w * 0.10, cy + h * 0.26)], WHITE, 1.5)
    cv.polygon(cv.arc_pts(cx + w * 0.12, cy + h * 0.28, w * 0.07, h * 0.05, 0, 180, 10), WHITE)


def scene_cricket(cv, x, y, w, h):
    cv.rect(x, y, w, h, (120, 165, 95))
    # pitch
    cv.rect(x + w * 0.32, y + h * 0.10, w * 0.36, h * 0.80, (220, 200, 150))
    # stumps
    for i in range(3):
        cv.line(x + w * (0.42 + i * 0.06), y + h * 0.16, x + w * (0.42 + i * 0.06), y + h * 0.30, (240, 220, 120), 2)
    # bat
    cv.polygon([(x + w * 0.55, y + h * 0.55), (x + w * 0.62, y + h * 0.52),
                (x + w * 0.70, y + h * 0.80), (x + w * 0.63, y + h * 0.83)], (210, 170, 110))
    cv.line(x + w * 0.585, y + h * 0.53, x + w * 0.52, y + h * 0.40, INK, 2.5)
    # ball
    cv.circle(x + w * 0.78, y + h * 0.30, 5, RED)
    cv.circle(x + w * 0.78, y + h * 0.30, 2, WHITE)


# ---------------------------------------------------------------- map

# Simplified continent outlines as (lon, lat) points.
CONTINENTS = [
    # North America
    [(-168, 66), (-150, 70), (-135, 69), (-125, 71), (-115, 73), (-100, 73),
     (-90, 74), (-82, 73), (-76, 71), (-68, 66), (-60, 60), (-55, 52),
     (-60, 47), (-65, 44), (-70, 42), (-74, 39), (-76, 35), (-80, 32),
     (-81, 26), (-84, 30), (-88, 29), (-90, 21), (-95, 19), (-97, 16),
     (-100, 17), (-105, 20), (-110, 24), (-115, 29), (-120, 34), (-124, 40),
     (-124, 48), (-130, 55), (-140, 60), (-152, 58), (-162, 58)],
    # Greenland
    [(-58, 64), (-52, 60), (-43, 60), (-40, 64), (-32, 68), (-22, 70),
     (-25, 74), (-35, 76), (-50, 74), (-58, 70)],
    # South America
    [(-79, 9), (-77, 4), (-80, -3), (-81, -6), (-77, -12), (-72, -18),
     (-70, -24), (-70, -30), (-72, -37), (-70, -44), (-68, -52), (-66, -55),
     (-68, -50), (-62, -42), (-58, -35), (-52, -32), (-48, -28), (-41, -23),
     (-38, -15), (-35, -8), (-37, -5), (-42, -3), (-48, 0), (-52, 4),
     (-58, 6), (-64, 9), (-72, 11)],
    # Africa
    [(-17, 15), (-16, 21), (-13, 27), (-9, 31), (-5, 35), (0, 36), (6, 37),
     (10, 37), (15, 32), (20, 32), (25, 31), (30, 31), (32, 30), (35, 28),
     (38, 22), (40, 18), (43, 12), (47, 11), (51, 11), (48, 5), (44, 0),
     (40, -5), (40, -12), (36, -18), (33, -25), (28, -32), (20, -35),
     (17, -32), (14, -27), (12, -18), (9, -10), (9, -1), (9, 4), (4, 6),
     (-3, 5), (-8, 4), (-12, 8), (-17, 12)],
    # Europe
    [(-10, 36), (-9, 38), (-9, 43), (-4, 44), (-2, 47), (-1, 46), (0, 49),
     (2, 51), (5, 53), (7, 55), (8, 57), (10, 58), (12, 56), (18, 56),
     (21, 55), (24, 58), (26, 60), (29, 60), (30, 59), (27, 55), (24, 54),
     (21, 54), (19, 54), (16, 55), (13, 55), (10, 54), (8, 57), (5, 58),
     (5, 55), (3, 51), (0, 50), (-2, 48), (-4, 44), (-5, 38), (-9, 37)],
    # Britain
    [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (0, 54), (1, 51), (-2, 50)],
    # Asia
    [(30, 36), (33, 36), (36, 36), (36, 33), (39, 31), (42, 29), (45, 29),
     (48, 30), (50, 29), (52, 27), (54, 26), (57, 26), (60, 25), (62, 24),
     (65, 25), (67, 24), (69, 22), (71, 21), (73, 20), (75, 17), (77, 10),
     (79, 9), (80, 11), (80, 15), (83, 18), (86, 20), (88, 22), (91, 22),
     (93, 20), (94, 17), (96, 16), (98, 11), (99, 7), (101, 3), (103, 2),
     (104, 6), (105, 9), (107, 11), (109, 14), (107, 19), (108, 21),
     (110, 20), (112, 22), (114, 22), (116, 23), (118, 25), (120, 27),
     (121, 30), (122, 32), (121, 35), (122, 38), (124, 40), (126, 40),
     (128, 38), (130, 42), (132, 43), (135, 44), (138, 46), (140, 45),
     (141, 48), (142, 52), (142, 56), (141, 60), (145, 59), (150, 59),
     (156, 60), (160, 60), (164, 62), (168, 64), (172, 65), (178, 66),
     (178, 68), (170, 70), (164, 70), (158, 71), (152, 72), (146, 72),
     (140, 72), (134, 72), (128, 72), (122, 73), (116, 73), (110, 74),
     (104, 76), (98, 76), (92, 75), (86, 74), (80, 73), (74, 72),
     (68, 70), (62, 69), (56, 68), (50, 68), (44, 67), (38, 67),
     (33, 66), (30, 62), (28, 58), (26, 54), (24, 50), (22, 46),
     (20, 44), (17, 42), (14, 41), (11, 39), (8, 37), (5, 36),
     (2, 36), (0, 36), (-2, 36), (-5, 36), (-10, 36)],
    # Japan
    [(130, 31), (132, 33), (134, 34), (137, 35), (139, 36), (140, 38),
     (141, 40), (142, 42), (143, 44), (141, 44), (140, 41), (139, 38),
     (136, 35), (133, 34), (131, 32)],
    # Australia
    [(113, -22), (114, -28), (115, -33), (117, -35), (121, -34), (124, -33),
     (129, -32), (132, -32), (135, -35), (138, -35), (140, -38), (144, -38),
     (147, -39), (150, -37), (153, -32), (153, -27), (151, -24), (149, -20),
     (146, -19), (143, -15), (142, -11), (140, -17), (137, -12), (136, -15),
     (135, -12), (132, -12), (130, -13), (127, -14), (124, -15), (122, -17),
     (119, -20), (116, -21)],
]

# (number, lon, lat, place, one-liner)
PINS = [
    (1, 77.2, 28.6, "NEW DELHI", "Parliament votes 850"),
    (2, 116.4, 39.9, "BEIJING", "Kim's state visit"),
    (3, -77.0, 38.9, "WASHINGTON", "Epstein files bill"),
    (4, -96.0, 41.3, "OMAHA", "Buffett dies at 96"),
    (5, -0.1, 51.5, "LONDON", "Caine dies at 93"),
    (6, 56.5, 26.5, "HORMUZ", "Brent tops $96"),
    (7, -118.2, 34.1, "LOS ANGELES", "Floods"),
    (8, -72.3, 18.5, "PORT-AU-PRINCE", "Hospital opens"),
]


def draw_map(cv, x, y, w, h):
    cv.rect(x, y, w, h, (206, 224, 235))
    # graticule
    for lon in range(-150, 181, 30):
        gx = x + (lon + 170) / 360.0 * w
        cv.line(gx, y, gx, y + h, (255, 255, 255), 0.7)
    for lat in range(-45, 76, 30):
        gy = y + (78 - lat) / 136.0 * h
        cv.line(x, gy, x + w, gy, (255, 255, 255), 0.7)
    # continents
    for poly in CONTINENTS:
        pts = []
        for lon, lat in poly:
            px = x + (lon + 170) / 360.0 * w
            py = y + (78 - lat) / 136.0 * h
            pts.append((px, py))
        cv.polygon(pts, (120, 150, 110))
        cv.polyline(pts, (90, 120, 85), 1.0, close=True)
    # pins
    for num, lon, lat, _place, _line in PINS:
        px = x + (lon + 170) / 360.0 * w
        py = y + (78 - lat) / 136.0 * h
        cv.circle(px, py, 9, RED)
        cv.circle(px, py, 9, WHITE, fill=False, t=1.2)
        draw_text(cv, px - 3.2, py - 6.5, str(num), 12, WHITE)


# ---------------------------------------------------------------- layout

def grid_panel(cv, x, y, w, h, title, body, scene, source):
    panel(cv, x, y, w, h)
    cv.rect(x, y, w, 17, NAVY)
    draw_text(cv, x + 6, y + 3, title, 12, WHITE)
    scene(x + w - 48, y + 20, 42, 42)
    draw_para(cv, x + 6, y + 22, body, 11, INK, w - 58, leading=13.5)
    draw_text(cv, x + 6, y + h - 13, source, 9, SLATE)


def draw_page():
    cv = Canvas(1024, 1024)
    cv.fill(PAPER)
    X0, W = 14, 996

    # ---- masthead ------------------------------------------------------
    cv.rect(X0, 10, W, 3, INK)
    draw_text(cv, X0, 20, "THE DAILY GLOBE", 56, INK)
    draw_text(cv, 700, 18, "THURSDAY", 18, RED)
    draw_text(cv, 700, 38, "3 DECEMBER 2026", 24, INK)
    draw_text(cv, 700, 66, "ONE DAY - ONE PAGE", 13, SLATE)
    draw_text(cv, X0, 84, "THE WORLD'S NEWS, DRAWN IN A SINGLE PICTURE  -  No. 337", 12, SLATE)
    cv.rect(X0, 102, W, 1.2, INK)

    # ---- headline ------------------------------------------------------
    draw_text(cv, X0, 110, "NEW DELHI  -  PARLIAMENT VOTES  -  THE DAY'S BIGGEST RESULT", 14, RED)
    draw_text(cv, X0, 124, "INDIA VOTES FOR", 48, INK)
    draw_text(cv, X0, 172, "A BIGGER HOUSE", 48, INK)
    draw_text(cv, 640, 124, "363", 48, RED)
    draw_text(cv, 640, 176, "VOTES IN FAVOUR", 15, INK)
    draw_text(cv, 640, 196, "Lok Sabha passes the delimitation", 13, SLATE)
    draw_text(cv, 640, 212, "and women's reservation bills.", 13, SLATE)
    draw_text(cv, X0, 226, "Total seats rise 790 to 850; a third for women.", 14, INK)

    # ---- hero row: 4 panels --------------------------------------------
    hy, hh = 244, 168
    pw = (W - 3 * 8) / 4
    hx = [X0 + i * (pw + 8) for i in range(4)]

    # 1 - parliament scene
    panel(cv, hx[0], hy, pw, hh)
    scene_parliament(cv, hx[0] + 8, hy + 8, pw - 16, 96)
    draw_text(cv, hx[0] + 8, hy + 110, "NEW DELHI", 13, RED)
    draw_para(cv, hx[0] + 8, hy + 128, "Parliament House, where the lower house voted.", 11, INK, pw - 16, leading=14)

    # 2 - seats chart
    panel(cv, hx[1], hy, pw, hh)
    draw_text(cv, hx[1] + 8, hy + 8, "THE VOTE IN NUMBERS", 13, NAVY)
    bar_chart(cv, hx[1] + 10, hy + 34, 128, 76, [("NOW", 790, SLATE), ("NEW", 850, RED)], 900)
    donut(cv, hx[1] + pw - 46, hy + 66, 26, 0.33, RED)
    draw_text(cv, hx[1] + pw - 62, hy + 61, "33%", 12, INK)
    draw_text(cv, hx[1] + 8, hy + 118, "33% of seats for women", 11, INK)
    draw_text(cv, hx[1] + 8, hy + 136, "Seats 790 to 850, 363 for", 11, INK)
    draw_text(cv, hx[1] + 8, hy + 152, "Delimitation + quota bills", 10, SLATE)

    # 3 - Buffett
    panel(cv, hx[2], hy, pw, hh)
    draw_text(cv, hx[2] + 8, hy + 8, "BUFFETT DIES AT 96", 13, NAVY)
    draw_text(cv, hx[2] + 8, hy + 30, "96", 58, INK)
    draw_text(cv, hx[2] + 118, hy + 40, "THE ORACLE", 13, RED)
    draw_text(cv, hx[2] + 118, hy + 57, "OF OMAHA", 13, RED)
    draw_text(cv, hx[2] + 118, hy + 76, "Berkshire", 11, SLATE)
    bar_chart(cv, hx[2] + 10, hy + 96, 128, 52, [("BRK 20%", 20, NAVY), ("S&P 10%", 10, SLATE)], 22)
    draw_text(cv, hx[2] + 146, hy + 100, "$20m 1965", 10, INK)
    draw_text(cv, hx[2] + 146, hy + 114, "to $1.2tn", 10, INK)
    draw_text(cv, hx[2] + 146, hy + 128, "today", 10, INK)
    draw_text(cv, hx[2] + 8, hy + 152, "Share: $25 to $850,000", 10, SLATE)

    # 4 - Beijing gate
    panel(cv, hx[3], hy, pw, hh)
    scene_gate(cv, hx[3] + 8, hy + 8, pw - 16, 96)
    draw_text(cv, hx[3] + 8, hy + 110, "BEIJING", 13, RED)
    draw_para(cv, hx[3] + 8, hy + 128, "Kim's first state visit to China in 15 years.", 11, INK, pw - 16, leading=14)

    # ---- UTC timeline strip --------------------------------------------
    ty, th = 420, 50
    cv.rect(X0, ty, W, th, NAVY)
    draw_text(cv, X0 + 8, ty + 4, "3 DECEMBER 2026  -  AS THE DAY UNFOLDED (UTC)", 13, WHITE)
    slots = [
        ("OVERNIGHT", "SoCal storm floods"),
        ("MORNING", "Kim arrives in Beijing"),
        ("MIDDAY", "Lok Sabha passes bill"),
        ("AFTERNOON", "Senate: Epstein files"),
        ("EVENING", "Brent crude tops $96"),
    ]
    sw = W / 5
    for i, (when, what) in enumerate(slots):
        sx = X0 + i * sw + 8
        cv.circle(sx + 4, ty + 28, 3, OCHRE)
        draw_text(cv, sx + 12, ty + 23, when, 10, (240, 200, 90))
        draw_text(cv, sx + 12, ty + 35, what, 10, WHITE)

    # ---- map row --------------------------------------------------------
    my, mh = 478, 182
    panel(cv, X0, my, 660, mh)
    draw_text(cv, X0 + 8, my + 6, "THE WORLD ON ONE MAP  -  WHERE IT HAPPENED", 13, NAVY)
    draw_map(cv, X0 + 8, my + 26, 644, mh - 34)
    panel(cv, 682, my, 328, mh)
    draw_text(cv, 690, my + 6, "THE EIGHT PINS", 13, NAVY)
    ly = my + 26
    for num, _lon, _lat, place, line in PINS:
        cv.circle(700, ly + 5, 8, RED)
        draw_text(cv, 697, ly - 1, str(num), 11, WHITE)
        draw_text(cv, 712, ly - 1, place + " - " + line, 10, INK)
        ly += 18
    draw_text(cv, 690, my + mh - 13, "Numbers match the pins on the map.", 10, SLATE)

    # ---- story grid: 4 x 3 ----------------------------------------------
    grid = [
        ("EPSTEIN FILES", "Senate votes unanimously to force release of more files.", scene_capitol, "AP"),
        ("OIL OVER $96", "Brent tops $96 a barrel as Hormuz shipping fears grow.", scene_tanker, "MARKETS"),
        ("SENSEX -852", "Sensex 83,630; Nifty 25,670, down a second day.", scene_market_down, "MARKETS"),
        ("CALIFORNIA FLOODS", "Life-threatening flash floods and mudslides lash the south.", scene_flood, "AP"),
        ("MICHAEL CAINE, 93", "The two-time Oscar winner dies; tributes pour in.", scene_clapper, "AP"),
        ("WORD OF THE YEAR", "Oxford picks 'slopaganda' as Word of the Year 2026.", scene_phone, "OXFORD UP"),
        ("HAITI HOSPITAL", "A new public hospital opens, a triumph over the gangs.", scene_hospital, "AP"),
        ("AID FOR SYRIA", "Trump authorises US military aid to Syria.", scene_plane, "AP"),
        ("CANADA HACKED", "Suspected AI-enabled attack hits the foreign-affairs portal.", scene_laptop, "AP"),
        ("SPACE WEAPON", "Pentagon: China recently tested a space weapon.", scene_satellite, "AP"),
        ("TEST DRAWN", "2nd Test drawn; series 0-0. Rahul is Player of the Series.", scene_cricket, "SPORT"),
        ("AIR INDIA CASH", "Tata approves Rs 11,500 cr after a Rs 22,238 cr loss.", scene_plane, "JAGRAN JOSH"),
    ]
    gw = (W - 3 * 8) / 4
    gh = 76
    for idx, (title, body, scene, source) in enumerate(grid):
        gx = X0 + (idx % 4) * (gw + 8)
        gy = 668 + (idx // 4) * (gh + 6)
        grid_panel(cv, gx, gy, gw, gh, title, body,
                   (lambda s: (lambda x, y, w, h: s(cv, x, y, w, h)))(scene), source)

    # ---- briefs ----------------------------------------------------------
    by = 916
    cv.rect(X0, by, W, 1.2, INK)
    draw_text(cv, X0, by + 8, "IN BRIEF", 14, RED)
    briefs = [
        ("1", "Trump urges a $1.5tn military budget to match China. (LOKMAT)"),
        ("2", "Modi urges all parties to pass the quota bills. (MATHRUBHUMI)"),
        ("3", "Thaksin's lese-majeste acquittal is upheld. (AFP)"),
        ("4", "Eisenkot is close to forming a new Israeli government. (AFP)"),
        ("5", "India-Bangladesh boundary talks in New Delhi. (MATHRUBHUMI)"),
        ("6", "Abel runs Berkshire; Howard Buffett chairs the board. (BERKSHIRE)"),
    ]
    for i, (num, text) in enumerate(briefs):
        bx = X0 + (i % 2) * (W / 2)
        byy = by + 28 + (i // 2) * 18
        draw_text(cv, bx, byy, num, 12, RED)
        draw_text(cv, bx + 15, byy, text, 10, INK)

    # ---- footer ----------------------------------------------------------
    fy = 998
    cv.rect(X0, fy - 6, W, 1.0, INK)
    draw_text(cv, X0, fy, "Sources: AP - AFP - Berkshire Hathaway - Oxford University Press - Jagran Josh - Mathrubhumi - Manila Times - Lokmat Times.", 10, SLATE)
    draw_text(cv, X0, fy + 12, "Drawn from reports of Thursday 3 December 2026. All figures as reported.", 10, SLATE)
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    cv = draw_page()
    png = encode_png(1024, 1024, cv.to_rgb())
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(png)
    print("wrote %s (%d bytes)" % (path, len(png)))
    if len(png) > 1048576:
        print("WARNING: over the 1 MiB cap", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
