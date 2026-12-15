"""Local check of what the web app will publish: every frame with its detections boxed, 5 x 4 to a sheet.

Usage: python tools/public_sheet.py        writes outputs/review/pub*.jpg
"""
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
S = json.loads((ROOT / "web/data/spots.json").read_text(encoding="utf-8"))
W, H, N = 480, 380, 20
for n in range(0, len(S), N):
    sh = Image.new("RGB", (W * 4, H * 5))
    for i, s in enumerate(S[n:n + N]):
        im = Image.open(ROOT / f"web/frames/{s['frame']}.webp").convert("RGB")
        d, bs = ImageDraw.Draw(im), [b["box"] for b in s["boxes"]]
        for b in bs:
            d.rectangle([b[0] * s["w"] - 2, b[1] * s["h"] - 2, b[2] * s["w"] + 2, b[3] * s["h"] + 2], outline=(255, 0, 60), width=2)
        x0, y0, x1, y1 = min(b[0] for b in bs) * s["w"], min(b[1] for b in bs) * s["h"], max(b[2] for b in bs) * s["w"], max(b[3] for b in bs) * s["h"]
        hw = max((x1 - x0) * .7, (y1 - y0) * 1.0, 200)
        hh = hw * (H - 22) / W
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        t = im.crop((int(cx - hw), int(cy - hh), int(cx + hw), int(cy + hh))).resize((W - 4, H - 24))
        q = (i % 4 * W, i // 4 * H)
        sh.paste(t, (q[0], q[1] + 22))
        ImageDraw.Draw(sh).text(q, f"{s['id']} {s['score']:.0f} " + ",".join(f"{b['cls'][:5]}{b['score']}" for b in s["boxes"][:4]), fill="white", font_size=15)
    sh.save(ROOT / f"outputs/review/pub{n // N}.jpg", quality=86)
print(len(S))
