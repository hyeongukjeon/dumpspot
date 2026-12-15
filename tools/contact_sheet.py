"""Local review sheets of kept waste items, cropped around the detections (not blurred, never publish).

Usage: python tools/contact_sheet.py [--run full] [--min 0.5] [--cls bag,litter] [--n 20] [--page 0] [--out sheet]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dumpspot.config import OUT  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--run", default="full")
ap.add_argument("--cls")
ap.add_argument("--min", type=float, default=0.5)
ap.add_argument("--max", type=float, default=1.01)
ap.add_argument("--n", type=int, default=20)
ap.add_argument("--page", type=int, default=0)
ap.add_argument("--dropped", default="")
ap.add_argument("--out", default="sheet")
a = ap.parse_args()
d = pd.read_parquet(OUT / f"items{'' if a.run == 'full' else '_' + a.run}.parquet")
d = d[(d.dropped == a.dropped) & (d.score >= a.min) & (d.score < a.max)]
if a.cls:
    d = d[d.cls.isin(a.cls.split(","))]
d = d.sample(frac=1, random_state=7) if a.run == "full" else d.sort_values("score", ascending=False)
print(len(d), "items")
d = d.iloc[a.page * a.n:(a.page + 1) * a.n]
W, H = 384, 320
sheet = Image.new("RGB", (W * 5, H * -(-len(d) // 5)), "black")
for i, r in enumerate(d.itertuples()):
    im = Image.open(OUT / "frames" / f"{r.frame}.jpg").convert("RGB")
    cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
    hw = max((r.x1 - r.x0) * 1.2, (r.y1 - r.y0) * 1.5, 130)
    hh = hw * (H - 22) / W
    box = [int(cx - hw), int(cy - hh), int(cx + hw), int(cy + hh)]
    ImageDraw.Draw(im).rectangle([r.x0 - 3, r.y0 - 3, r.x1 + 3, r.y1 + 3], outline=(255, 60, 60), width=max(2, int(hw / 120)))
    x, y = i % 5 * W, i // 5 * H
    sheet.paste(im.crop(box).resize((W - 4, H - 24)), (x, y + 22))
    ImageDraw.Draw(sheet).text((x + 3, y + 1), f"{r.cls} {r.score:.2f}  {r.frame[2:]}", fill="white", font_size=16)
(OUT / "review").mkdir(exist_ok=True)
sheet.save(OUT / "review" / f"{a.out}.jpg", quality=85)
