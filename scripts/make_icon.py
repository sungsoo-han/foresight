"""The original ForeSight icon studies. The current glass artwork lives in app/app-icon.png.
Keep the master opaque and full bleed. macOS supplies the rounded mask.
To refresh the packaged icons, launch artwork and favicon from the repo root, run

  (cd app && npm run tauri -- icon app-icon.png)
  cp app/src-tauri/icons/icon.png ui/public/launch.png
  cp app/src-tauri/icons/64x64.png ui/public/favicon.png

Original design: one bold, chunky white mark on the blue → violet → red gradient squircle (the two parties
meeting), finished with fine film grain. The mark is filled white fading to a soft tint, with a gentle drop shadow,
in the style of current macOS app icons. Shapes come from distance fields at 2x, then downsampled.

  engine/.venv/bin/python scripts/make_icon.py out.png [mark]     mark = paths (default) | signal | signal-reversed | lens
"""
import sys

import numpy as np
from PIL import Image, ImageFilter

S = 2048
rng = np.random.default_rng(2028)
y, x = np.mgrid[0:S, 0:S].astype(np.float32)
u, v = x / S - 0.5, y / S - 0.5
PX = 1.0 / S


def cover(d):
    """Antialiased coverage of the region d < 0."""
    return np.clip(0.5 - d / (1.5 * PX), 0, 1)


def seg(ax, ay, bx, by):
    px, py = u - ax, v - ay
    dx, dy = bx - ax, by - ay
    h = np.clip((px * dx + py * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(px - h * dx, py - h * dy), h


def polyline(pts):
    """Distance to a polyline, and the position along it (0 … 1)."""
    lens = [np.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    total, acc = sum(lens), 0.0
    d = np.full((S, S), 9.0, np.float32)
    along = np.zeros((S, S), np.float32)
    for (a, b), L in zip(zip(pts, pts[1:]), lens):
        di, h = seg(*a, *b)
        along = np.where(di < d, (acc + h * L) / total, along)
        d = np.minimum(d, di)
        acc += L
    return d, along


def bezier(p0, p1, p2, p3, n=48):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = (np.array(p, np.float32) for p in (p0, p1, p2, p3))
    return [tuple(q) for q in ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3)]


# ── background ──
half, n = 0.4023, 5.0
body = (np.abs(u) / half) ** n + (np.abs(v) / half) ** n
mask = np.clip((1.0 - body) * 60, 0, 1)
t = np.clip(((u + v) / (2 * half) + 1) / 2, 0, 1)
t = np.clip(t + 0.05 * np.sin(6.0 * u - 3.5 * v), 0, 1)[..., None]
stops = [(0.00, (0, 150, 255)), (0.22, (8, 82, 245)), (0.45, (52, 38, 205)), (0.62, (128, 28, 178)),
         (0.80, (222, 28, 92)), (0.92, (255, 38, 48)), (1.00, (255, 86, 36))]
bg = np.zeros((S, S, 3), np.float32)
for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
    w = np.clip((t - t0) / (t1 - t0), 0, 1)
    bg = np.where((t >= t0) & (t <= t1), np.array(c0, np.float32) * (1 - w) + np.array(c1, np.float32) * w, bg)
bg += np.exp(-((u + 0.36) ** 2 + (v + 0.36) ** 2) / 0.05)[..., None] * np.array([30, 45, 30], np.float32)


# ── marks ──
def mark_paths():
    """Two paths, one from each side of the race, that sweep in and merge into one line forward: the outcome."""
    w = 0.046
    top = bezier((-0.255, -0.150), (-0.060, -0.150), (-0.050, 0.0), (0.090, 0.0))
    bot = bezier((-0.255, 0.150), (-0.060, 0.150), (-0.050, 0.0), (0.090, 0.0))
    d1, _ = polyline(top)
    d2, _ = polyline(bot)
    d3, _ = seg(0.080, 0.0, 0.135, 0.0)
    shape = cover(np.minimum(np.minimum(d1, d2), d3) - w)
    dot = cover(np.hypot(u - 0.262, v) - 0.052)
    return np.maximum(shape, dot)


def mark_signal():
    """A forecast line: a rising, rounded zig-zag that lands on a dot (the call)."""
    d, _ = polyline([(-0.250, 0.150), (-0.105, 0.010), (-0.005, 0.100), (0.115, -0.025)])
    line = cover(d - 0.046)
    c = (0.215, -0.120)
    return np.maximum(line, cover(np.hypot(u - c[0], v - c[1]) - 0.070))


def mark_lens():
    """A lens: a heavy ring open towards the future (right), with the pupil set forward in it."""
    r, w, gap = 0.200, 0.050, np.radians(48)
    cx = -0.015
    rad, ang = np.hypot(u - cx, v), np.arctan2(v, u - cx)
    ring = cover(np.abs(rad - r) - w) * ~(np.abs(ang) < gap)
    for s in (1, -1):
        ring = np.maximum(ring, cover(np.hypot(u - cx - r * np.cos(gap), v - s * r * np.sin(gap)) - w))
    return np.maximum(ring, cover(np.hypot(u - cx - 0.035, v) - 0.068))


name = sys.argv[2] if len(sys.argv) > 2 else "paths"
marks = {"paths": mark_paths, "signal": mark_signal, "lens": mark_lens,
         "signal-reversed": lambda: np.fliplr(mark_signal())}   # the line runs right to left, rising to the dot
cov = marks[name]()


def blur(a, s):
    return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(S * s)), np.float32) / 255


# drop shadow: soft, offset down, tinted by the colour beneath
shadow = np.roll(blur(cov, 0.018), int(S * 0.016), axis=0)
img = bg * (1 - 0.32 * shadow[..., None])
# fill: white at the top fading to a pale lavender-rose at the bottom, with a faint top-edge highlight
k = np.clip((v + 0.20) / 0.40, 0, 1)[..., None]
fill = (1 - k) * np.array([255, 255, 255], np.float32) + k * np.array([232, 214, 246], np.float32)
edge = np.clip(cov - np.roll(cov, int(S * 0.004), axis=0), 0, 1)[..., None]       # top edges of the shape
fill = fill * (1 - 0.0 * edge) + 0 * edge
a = cov[..., None]
img = img * (1 - a) + fill * a
img = np.clip(img, 0, 255)
out = Image.fromarray(np.dstack([img, mask * 255]).astype(np.uint8), "RGBA").resize((1024, 1024), Image.LANCZOS)

# fine film grain at the final size, inside the squircle only
arr = np.asarray(out, np.float32).copy()
g = rng.normal(0, 1, (1024, 1024)).astype(np.float32)
g = 0.75 * g + 0.25 * (g + np.roll(g, 1, 0) + np.roll(g, 1, 1) + np.roll(np.roll(g, 1, 0), 1, 1)) / 2.0
lum = arr[..., :3].mean(axis=2) / 255
amp = 10 * (0.6 + 0.8 * lum * (1 - lum)) * (arr[..., 3] > 0)
arr[..., :3] = np.clip(arr[..., :3] + (g * amp)[..., None], 0, 255)
Image.fromarray(arr.astype(np.uint8), "RGBA").save(sys.argv[1] if len(sys.argv) > 1 else "icon.png")
