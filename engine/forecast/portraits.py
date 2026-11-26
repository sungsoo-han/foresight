"""Black-and-white portraits, all treated the same way so they look like one set (Samuel's reference: classic
presidential portraits). Source: each person's Wikipedia lead image (usually the official portrait).

Treatment: grayscale → auto-levels (1% clip) → brightness matched to a common mean → a touch of contrast →
4:5 head-and-shoulders crop (upper-centre) → 480×600 JPEG."""
from __future__ import annotations

import io
import math
import threading
from pathlib import Path
from typing import Optional

from PIL import Image, ImageOps, ImageStat

from .db import store
from .paths import data_dir
from .scrapers.base import fetch

SIZE = (480, 600)
TARGET_MEAN = 128.0       # every portrait gets the same overall brightness ("same opacity")
VERSION = "bw1"           # bump to re-process cached portraits after changing the treatment


def photo_path(cid: str) -> Path:
    d = data_dir() / "photos"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{cid}.{VERSION}.jpg"


def process(raw: bytes) -> bytes:
    im = Image.open(io.BytesIO(raw))
    im = ImageOps.exif_transpose(im).convert("L")
    # 4:5 crop: keep the full width when the photo is tall (portraits), favouring the top where faces are.
    w, h = im.size
    target = SIZE[0] / SIZE[1]
    if w / h > target:                       # too wide: crop the sides, centred
        nw = int(h * target)
        im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
    else:                                     # too tall: crop from near the top
        nh = int(w / target)
        top = int(min(h - nh, h * 0.04))
        im = im.crop((0, top, w, top + nh))
    im = im.resize(SIZE, Image.LANCZOS)
    im = ImageOps.autocontrast(im, cutoff=1)
    # Match brightness with a gamma curve so mid-tones move but the black and white points stay put.
    mean = min(254.0, max(1.0, ImageStat.Stat(im).mean[0]))
    g = max(0.6, min(1.6, math.log(TARGET_MEAN / 255.0) / math.log(mean / 255.0)))
    im = im.point([int(round(255 * ((i / 255.0) ** g))) for i in range(256)])
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88, optimize=True, progressive=True)
    return out.getvalue()


def ensure(cid: str) -> Optional[Path]:
    """Return the processed portrait, downloading and converting it if needed. None if there's no photo."""
    p = photo_path(cid)
    if p.exists():
        return p
    row = store.q1("SELECT thumbnail_url FROM wiki_bios WHERE candidate_id=?", (cid,))
    if not row or not row["thumbnail_url"]:
        return None
    r = fetch(row["thumbnail_url"], source_id="wiki_bios", cache_s=30 * 86400)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(process(r.content))
    tmp.replace(p)               # atomic: a half-written image is never served
    return p


_queued: set[str] = set()
_qlock = threading.Lock()


def ensure_later(cid: str) -> None:
    """Fetch one portrait in the background (the photo endpoint never blocks on a download)."""
    with _qlock:
        if cid in _queued:
            return
        _queued.add(cid)

    def run() -> None:
        try:
            ensure(cid)
        except Exception:
            pass
        finally:
            with _qlock:
                _queued.discard(cid)

    threading.Thread(target=run, daemon=True, name=f"portrait-{cid}").start()


def prefetch(ids: list[str]) -> int:
    """Download and convert missing portraits (called after the bios refresh, top candidates first)."""
    n = 0
    for cid in ids:
        try:
            if not photo_path(cid).exists() and ensure(cid):
                n += 1
        except Exception:
            continue
    return n
