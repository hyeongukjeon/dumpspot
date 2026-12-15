"""Local review sheets of detected masks (not blurred, never publish).

Usage: python tools/contact_sheet.py RUN [--cls bag,bag_pile] [--min 0.4] [--n 12] [--out NAME]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dumpspot.config import OUT  # noqa: E402
from dumpspot.segment import PROMPTS, unrle  # noqa: E402

COL = {"bag": (255, 60, 60), "bag_pile": (255, 140, 0), "cardboard": (200, 140, 60), "furniture": (190, 80, 255),
       "styrofoam": (0, 220, 255), "litter": (255, 230, 0), "bottle": (60, 160, 255), "cup": (255, 90, 200), "can": (0, 255, 140)}

ap = argparse.ArgumentParser()
ap.add_argument("run")
ap.add_argument("--cls", default=",".join(k for k, (g, _) in PROMPTS.items() if g == "waste"))
ap.add_argument("--min", type=float, default=0.4)
ap.add_argument("--n", type=int, default=12)
ap.add_argument("--page", type=int, default=0)
ap.add_argument("--cols", type=int, default=4)
ap.add_argument("--out", default="sheet")
a = ap.parse_args()
want = set(a.cls.split(","))
rows = []
for line in (OUT / "detections" / f"{a.run}.jsonl").open(encoding="utf-8"):
    r = json.loads(line)
    hits = [d for d in r["found"] if d["cls"] in want and d["score"] >= a.min]
    if hits:
        rows.append((max(d["score"] for d in hits), r, hits))
rows.sort(key=lambda x: -x[0])
print(len(rows), "frames match")
rows = rows[a.page * a.n:(a.page + 1) * a.n]
W, H = 480, 480
sheet = Image.new("RGB", (W * a.cols, H * -(-len(rows) // a.cols)), "black")
for i, (_, r, hits) in enumerate(rows):
    im = np.asarray(Image.open(OUT / "frames" / f"{r['frame']}.jpg").convert("RGB")).astype(float)
    for d in hits:
        m = unrle(d["rle"], r["h"], r["w"])
        im[m] = im[m] * 0.5 + np.array(COL.get(d["cls"], (0, 255, 0))) * 0.5
    pic = Image.fromarray(im.astype(np.uint8))
    dr = ImageDraw.Draw(pic)
    for d in hits:
        dr.rectangle(d["box"], outline=COL.get(d["cls"], (0, 255, 0)), width=4)
        dr.text((d["box"][0] + 4, max(d["box"][1] - 34, 0)), f"{d['cls']} {d['score']:.2f}", fill="white", font_size=30, stroke_width=3, stroke_fill="black")
    pic.thumbnail((W - 6, H - 28))
    x, y = i % a.cols * W, i // a.cols * H
    sheet.paste(pic, (x, y + 24))
    ImageDraw.Draw(sheet).text((x + 4, y + 2), r["frame"], fill="white", font_size=18)
(OUT / "review").mkdir(exist_ok=True)
sheet.save(OUT / "review" / f"{a.out}.jpg", quality=85)
