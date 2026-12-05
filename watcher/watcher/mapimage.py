"""A picture of the regions map for the digest email: the 13 regions in the map's own colours, with each
region's number of findings this week. Plain code (Pillow); no AI.

Boundaries come from the map repository's public/data/*.geojson, kept in cache/map/ and refreshed weekly.
If they can't be fetched and there's no cached copy, the digest goes out without the picture.
"""
from __future__ import annotations

import io
import json
import math
import time
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache" / "map"
RAW = "https://raw.githubusercontent.com/vasantchariai-dev/uk-intel-map-v2/main/public/data/{}.geojson"
FONTS = Path("/System/Library/Fonts/Supplemental")

# The map's colours (src/labels.ts and src/map.ts in the map repository).
TIER = {"priority": (0, 135, 108), "watching": (232, 99, 10)}
GREY = (80, 90, 95)
INK = (11, 12, 12)
WHITE = (255, 255, 255)
SHORT = {"wm": "West Midlands", "ccr": "Cardiff", "gcr": "Glasgow", "bel": "Belfast", "sy": "South Yorkshire",
         "em": "East Midlands", "yny": "York and North Yorkshire", "mk": "Milton Keynes", "ne": "North East",
         "wy": "West Yorkshire", "gm": "Greater Manchester", "tv": "Tees Valley", "lcr": "Liverpool"}
# Where each name goes relative to its count, so neighbouring labels don't collide.
SIDE = {"lcr": "left", "gm": "below", "wy": "right", "sy": "right", "yny": "left", "tv": "right", "ne": "right",
        "em": "right", "wm": "left", "mk": "left", "ccr": "left", "gcr": "left", "bel": "left"}

W = 1200            # pixels; shown at 600 wide in the email, so it's sharp on phones
MARGIN = 40
LEGEND = 120


def boundaries() -> Optional[Tuple[dict, dict]]:
    CACHE.mkdir(parents=True, exist_ok=True)
    out = []
    for name in ("regions", "other-regions"):
        path = CACHE / f"{name}.geojson"
        if not path.exists() or time.time() - path.stat().st_mtime > 7 * 86400:
            try:
                req = urllib.request.Request(RAW.format(name), headers={"User-Agent": "CPC-council-watcher/0.1"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    body = r.read()
                json.loads(body)                       # only keep it if it's valid
                path.write_bytes(body)
            except Exception:                          # noqa: BLE001 - fall back to the cached copy
                pass
        if not path.exists():
            return None
        out.append(json.loads(path.read_text()))
    return out[0], out[1]


def _rings(geom: dict) -> List[List[Tuple[float, float]]]:
    """Outer rings only (holes are tiny at this scale)."""
    if geom["type"] == "Polygon":
        return [geom["coordinates"][0]]
    if geom["type"] == "MultiPolygon":
        return [p[0] for p in geom["coordinates"]]
    return []


def _merc(lng: float, lat: float) -> Tuple[float, float]:
    return lng, math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def _centre(rings) -> Tuple[float, float]:
    """Area-weighted centre of the largest ring, in projected units."""
    best, best_area = None, 0.0
    for ring in rings:
        pts = [_merc(*p) for p in ring]
        a = cx = cy = 0.0
        for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]):
            cross = x1 * y2 - x2 * y1
            a += cross
            cx += (x1 + x2) * cross
            cy += (y1 + y2) * cross
        if abs(a) > best_area and a:
            best_area, best = abs(a), (cx / (3 * a), cy / (3 * a))
    return best or _merc(*rings[0][0])


def _font(size: int, bold: bool = False):
    name = "Arial Bold.ttf" if bold else "Arial.ttf"
    try:
        return ImageFont.truetype(str(FONTS / name), size)
    except OSError:
        return ImageFont.load_default()


def _dashed(draw, pts, fill, width, dash=16, gap=10):
    """A dashed line along a path. The pattern carries on round corners, so a boundary with many short
    segments still looks dashed."""
    on, left = True, dash                 # drawing or not, and how much of this dash or gap remains
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        seg = math.hypot(x2 - x1, y2 - y1)
        pos = 0.0
        while pos < seg:
            step = min(left, seg - pos)
            if on and seg:
                t1, t2 = pos / seg, (pos + step) / seg
                draw.line([(x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1), (x1 + (x2 - x1) * t2, y1 + (y2 - y1) * t2)],
                          fill=fill, width=width)
            pos += step
            left -= step
            if left <= 0:
                on = not on
                left = dash if on else gap


def area(region_ids: List[str], tiers: Dict[str, str]) -> Optional[bytes]:
    """A fixed picture of some regions (a colleague's area), drawn once and kept in cache/map/.
    It has no counts, so it doesn't change from week to week."""
    path = CACHE / f"area-{'-'.join(sorted(region_ids))}.png"
    if path.exists():
        return path.read_bytes()
    png = render({}, tiers, focus=region_ids)
    if png:
        path.write_bytes(png)
    return png


def render(counts: Dict[str, int], tiers: Dict[str, str], what: str = "Findings this week",
           focus: Optional[List[str]] = None) -> Optional[bytes]:
    """focus: zoom to these regions, name only them, and draw no counts (see area())."""
    data = boundaries()
    if not data:
        return None
    regions, others = data
    feats = [f for f in regions["features"] if f["properties"]["id"] in tiers]
    xs, ys = [], []
    for f in (feats if not focus else [f for f in feats if f["properties"]["id"] in focus]):
        for ring in _rings(f["geometry"]):
            for p in ring:
                x, y = _merc(*p)
                xs.append(x)
                ys.append(y)
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    if focus:                                         # room round the area, and not too long and thin
        pad = 0.25 * max(x1 - x0, y1 - y0)
        x0, x1, y0, y1 = x0 - pad, x1 + pad, y0 - pad, y1 + pad
        if (y1 - y0) < 0.6 * (x1 - x0):
            extra = (0.6 * (x1 - x0) - (y1 - y0)) / 2
            y0, y1 = y0 - extra, y1 + extra
    scale = (W - 2 * MARGIN) / (x1 - x0)
    h_map = int((y1 - y0) * scale) + 2 * MARGIN
    H = h_map + LEGEND
    to_px = lambda p: (MARGIN + (_merc(*p)[0] - x0) * scale, MARGIN + (y1 - _merc(*p)[1]) * scale)

    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img, "RGBA")
    for f in others["features"]:                       # the rest of the UK, in grey, as on the map
        for ring in _rings(f["geometry"]):
            pts = [to_px(p) for p in ring]
            draw.polygon(pts, fill=(229, 230, 231, 255), outline=(190, 193, 195, 255))
    for f in feats:
        if focus and f["properties"]["id"] not in focus:     # other watched regions: plain grey, like the rest
            for ring in _rings(f["geometry"]):
                draw.polygon([to_px(p) for p in ring], fill=(229, 230, 231, 255), outline=(190, 193, 195, 255))
            continue
        tier = tiers[f["properties"]["id"]]
        c = TIER.get(tier, GREY)
        for ring in _rings(f["geometry"]):
            pts = [to_px(p) for p in ring]
            draw.polygon(pts, fill=c + (60 if tier == "priority" else 45,))
            if tier == "priority":
                draw.line(pts + pts[:1], fill=c + (255,), width=4, joint="curve")
            else:
                _dashed(draw, pts + pts[:1], c + (255,), 4)

    num, label = _font(30, bold=True), _font(25, bold=True)
    for f in feats:
        rid = f["properties"]["id"]
        if focus and rid not in focus:
            continue
        cx, cy = _centre(_rings(f["geometry"]))
        px, py = MARGIN + (cx - x0) * scale, MARGIN + (y1 - cy) * scale
        n = counts.get(rid, 0)
        c = TIER.get(tiers[rid], GREY)
        r = 27
        if focus:
            r = 0
            at, anchor = (px, py), "mm"
            draw.text(at, SHORT.get(rid, f["properties"]["name"]), font=_font(34, bold=True), fill=INK, anchor=anchor,
                      stroke_width=6, stroke_fill=WHITE)
            continue
        if n:
            draw.ellipse([px - r, py - r, px + r, py + r], fill=c + (255,), outline=WHITE, width=3)
            draw.text((px, py), str(n), font=num, fill=WHITE, anchor="mm")
        else:
            r = 9
            draw.ellipse([px - r, py - r, px + r, py + r], fill=WHITE, outline=c + (255,), width=3)
        name = SHORT.get(rid, f["properties"]["name"])
        side = SIDE.get(rid, "right")
        if side == "right":
            at, anchor = (px + r + 8, py), "lm"
        elif side == "left":
            at, anchor = (px - r - 8, py), "rm"
        else:
            at, anchor = (px, py + r + 6), "mt"
        draw.text(at, name, font=label, fill=INK, anchor=anchor, stroke_width=5, stroke_fill=WHITE)

    # Legend: colour is never the only signal, so each key says what it means in words.
    draw.rectangle([0, h_map, W, H], fill=WHITE)
    y = h_map + 20
    key = _font(24)
    draw.line([(MARGIN, h_map + 4), (W - MARGIN, h_map + 4)], fill=(177, 180, 182), width=2)
    x = MARGIN
    for tier, words in (("priority", "Priority region"), ("watching", "Region we're watching")):
        c = TIER[tier]
        draw.rectangle([x, y + 4, x + 44, y + 30], fill=c + (60 if tier == "priority" else 45,))
        if tier == "priority":
            draw.rectangle([x, y + 4, x + 44, y + 30], outline=c + (255,), width=4)
        else:
            _dashed(draw, [(x, y + 4), (x + 44, y + 4), (x + 44, y + 30), (x, y + 30), (x, y + 4)], c + (255,), 4,
                    dash=8, gap=5)
        draw.text((x + 56, y + 17), words, font=key, fill=INK, anchor="lm")
        x += 56 + int(draw.textlength(words, font=key)) + 48
    if focus:
        draw.text((MARGIN, y + 66), "Grey areas are outside your regions. Click the map to open the live version.",
                  font=key, fill=INK, anchor="lm")
    else:
        draw.ellipse([MARGIN, y + 48, MARGIN + 36, y + 84], fill=GREY + (255,))
        draw.text((MARGIN + 18, y + 66), "n", font=_font(22, bold=True), fill=WHITE, anchor="mm")
        draw.text((MARGIN + 50, y + 66), f"{what}. Grey areas aren't watched.", font=key, fill=INK, anchor="lm")

    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
