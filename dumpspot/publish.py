"""Step 6. Build everything the public web app shows, with faces and number plates blurred first.

Only representative frames of ranked sightings are published. Blurring uses a dedicated SAM 3 pass on
each of them (heads, faces, number plates, at a low threshold so it errs towards blurring too much) plus
the top of every person mask. The blur runs before any crop or cutout is made.
Writes web/data/*.json and web/frames/*.

Usage: python -m dumpspot.publish [--max 80]
"""
from __future__ import annotations

import argparse
import json

import cv2
import numpy as np
import pandas as pd
from PIL import Image

from dumpspot.config import DATA, OUT, ROOT
from dumpspot.hotspots import parts
from dumpspot.segment import Segmenter, unrle

PRIVATE = {"head": ("privacy", "human head"), "face": ("privacy", "face"), "plate": ("privacy", "license plate"), "person": ("privacy", "person")}
PART_NAMES = {"cover": "Sidewalk covered", "count": "Number of items", "pile": "Piled up"}
WEB = ROOT / "web"
RULES = json.loads((ROOT / "rules" / "seoul_disposal.json").read_text(encoding="utf-8"))


def blur(img: np.ndarray, found: list[dict]) -> tuple[np.ndarray, int]:
    h, w = img.shape[:2]
    mask, n = np.zeros((h, w), np.uint8), 0
    for d in found:
        x0, y0, x1, y1 = d["box"]
        if d["cls"] == "person":
            y1 = y0 + max(int((y1 - y0) * 0.22), 6)
            part = unrle(d["rle"], h, w)
            part[y1:] = False
        else:
            part = unrle(d["rle"], h, w)
            part[max(y0, 0):y1, max(x0, 0):x1] = True
        grow = max(3, int(0.25 * min(x1 - x0, y1 - y0)))
        mask |= cv2.dilate(part.astype(np.uint8), np.ones((2 * grow + 1, 2 * grow + 1), np.uint8))
        n += d["cls"] != "person"
    k = max(31, w // 24 | 1)
    small = cv2.resize(cv2.resize(img, (w // 24, h // 24), interpolation=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_LINEAR)
    soft = cv2.GaussianBlur(small, (k | 1, k | 1), 0)
    m = cv2.GaussianBlur(mask.astype(np.float32), (9, 9), 0)[..., None]
    m = np.maximum(m, mask[..., None])
    return (img * (1 - m) + soft * m).astype(np.uint8), n


def district(code: str) -> str | None:
    return next((d for d, v in RULES["put_out_hours"].items() if code in v["codes"]), None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=80)
    a = ap.parse_args()
    s = pd.read_parquet(OUT / "sightings.parquet").sort_values("score", ascending=False)
    skip = ROOT / "data" / "do_not_publish.txt"
    if skip.exists():
        s = s[~s.frame.isin(skip.read_text(encoding="utf-8").split())]
    s = s.head(a.max)
    items = pd.read_parquet(OUT / "items.parquet")
    man = pd.read_parquet(DATA / "manifest.parquet").set_index("id")
    frames = pd.read_parquet(OUT / "frames.parquet").set_index("frame")
    raw = {}
    for line in (OUT / "detections" / "full.jsonl").open(encoding="utf-8"):
        name = line[11:line.index('"', 11)]
        if name in set(s.frame):
            raw[name] = json.loads(line)
    for sub in ("frames", "data"):
        (WEB / sub).mkdir(parents=True, exist_ok=True)
    for f in (WEB / "frames").glob("*.webp"):
        f.unlink()
    seg, out = Segmenter(PRIVATE), []
    codes = {f: f"s{i:03d}" for i, f in enumerate(dict.fromkeys(s.frame))}   # public names say nothing about the file
    clean = {}
    for f, pub in codes.items():
        im = Image.open(OUT / "frames" / f"{f}.jpg").convert("RGB")
        arr, n = blur(np.asarray(im), seg(im))
        clean[f] = arr
        Image.fromarray(arr).save(WEB / "frames" / f"{pub}.webp", quality=80)
    thr = json.loads((OUT / "run.json").read_text())["threshold"]
    for r in s.itertuples():
        pub, d = codes[r.frame], raw[r.frame]
        fam = {"small": {"litter", "bottle", "cup", "can"}}.get(r.family, {"bag", "bag_pile", "cardboard", "styrofoam"})
        keep = items[(items.frame == r.frame) & (items.dropped == "") & (items.score >= thr) & items.cls.isin(fam)]
        mask, boxes, big = np.zeros((d["h"], d["w"]), bool), [], None
        for k in keep.itertuples():
            hit = next(x for x in d["found"] if x["cls"] == k.cls and x["score"] == k.score and x["box"] == [k.x0, k.y0, k.x1, k.y1])
            one = unrle(hit["rle"], d["h"], d["w"])
            mask |= one
            big = one if big is None or one.sum() > big.sum() else big
            boxes.append({"cls": k.cls, "score": round(k.score, 2), "box": [round(k.x0 / d["w"], 4), round(k.y0 / d["h"], 4), round(k.x1 / d["w"], 4), round(k.y1 / d["h"], 4)]})
        name = f"{pub}_{r.family}"
        alpha = np.zeros((d["h"], d["w"], 4), np.uint8)
        alpha[mask] = (255, 190, 0, 150)
        edge = cv2.dilate(mask.astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool) & ~mask
        alpha[edge] = (255, 255, 255, 255)
        Image.fromarray(alpha).save(WEB / "frames" / f"{name}_mask.webp", quality=60)
        ys, xs = np.nonzero(mask)
        show = mask
        if len(xs) < 0.3 * np.ptp(xs) * np.ptp(ys):   # items far apart: the picture shows the largest one
            show = big
            ys, xs = np.nonzero(show)
        x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
        cut = np.dstack([clean[r.frame], show.astype(np.uint8) * 255])[y0:y1, x0:x1]
        ci = Image.fromarray(cut)
        ci.thumbnail((160, 160))
        ci.save(WEB / "frames" / f"{name}_cut.webp", quality=85)
        m = man.loc[r.source]
        when = m.taken + pd.Timedelta(seconds=float(frames.loc[r.frame, "t"]))
        out.append({"id": name, "frame": pub, "area": r.place, "district": district(r.code), "date": r.date, "time": when.strftime("%H:%M"),
                    "lat": round(r.lat, 5), "lon": round(r.lon, 5), "loc": r.loc, "family": r.family, "score": r.score, "items": int(r.n),
                    "parts": [[PART_NAMES[k], round(v, 1)] for k, v in parts(r.cover, r.n, r.pile).items()],
                    "pile": bool(r.pile), "cover": round(float(min(r.cover, 1)), 3), "seen_frames": int(r.frames), "boxes": boxes, "w": d["w"], "h": d["h"]})
    cells = pd.read_parquet(OUT / "cells.parquet")
    (WEB / "data" / "spots.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    (WEB / "data" / "cells.json").write_text(json.dumps([{"lat": round(c.lat, 5), "lon": round(c.lon, 5), "hot": c.hot, "frames": int(c.frames), "sightings": int(c.sightings), "area": c.place}
                                                        for c in cells.itertuples()]), encoding="utf-8")
    (WEB / "data" / "rules.json").write_text(json.dumps(RULES, ensure_ascii=False), encoding="utf-8")
    ev = OUT / "evaluation.json"
    vids = man[man.kind == "video"]
    (WEB / "data" / "meta.json").write_text(json.dumps({
        "frames": int((~frames.blurry).sum()), "photos": int((man.kind == "photo").sum()), "videos": len(vids), "minutes": round(float(vids.duration_s.sum() / 60)),
        "days": int(man.date.nunique()), "areas": int(man.area.nunique()), "sightings": len(pd.read_parquet(OUT / "sightings.parquet")), "threshold": thr,
        "evaluation": json.loads(ev.read_text()) if ev.exists() else None}), encoding="utf-8")
    print(len(out), "sightings,", len(codes), "frames published")


if __name__ == "__main__":
    main()
