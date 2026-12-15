"""Step 4. Turn raw SAM 3 instances into waste items lying in the street.

Four checks remove what is not waste left on the ground:
  carried  - the item touches a person and either ends above that person's feet or the feet are out of
             frame, so someone is holding it
  binned   - the item sits inside a trash bin
  lookalike - a look-alike prompt (bench, cabinet, sandbag ...) scores higher on the same pixels
  tiny     - the item is too small to be judged
Overlapping detections from different prompts are merged into one item (best score wins).
Writes outputs/items.parquet (every candidate, with the reason it was dropped) and frame_stats.parquet.

Usage: python -m dumpspot.items [--run full]
"""
from __future__ import annotations

import argparse
import json

import cv2
import numpy as np
import pandas as pd

from dumpspot.config import OUT
from dumpspot.segment import PROMPTS, unrle

WASTE = [k for k, (g, _) in PROMPTS.items() if g == "waste"]
CTX_MIN = 0.4        # score for sidewalk, road, bin and person masks
MIN_AREA = 0.00015   # share of the image
TOUCH = 0.02         # gap to a person, as a share of that person's height
LIFT = 0.04          # how far above the feet a carried item ends, same unit
SOLID = {"x_cabinet", "x_bench", "x_planter", "x_sandbag", "x_cart", "x_manhole", "x_handbag"}  # must match in both directions; leaves only cover
SMALL = {"litter", "bottle", "cup", "can"}


def union(found: list[dict], cls: str, h: int, w: int) -> np.ndarray:
    out = np.zeros((h, w), bool)
    for d in found:
        if d["cls"] == cls and d["score"] >= CTX_MIN:
            out |= unrle(d["rle"], h, w)
    return out


def carried(box, mask, people) -> bool:
    for pbox, pmask in people:
        ph = pbox[3] - pbox[1]
        pad = max(int(TOUCH * ph), 2)
        if box[2] + pad < pbox[0] or box[0] - pad > pbox[2] or box[3] + pad < pbox[1] or box[1] - pad > pbox[3]:
            continue
        near = cv2.dilate(mask.astype(np.uint8), np.ones((2 * pad + 1, 2 * pad + 1), np.uint8)).astype(bool)
        if (near & pmask).any() and (box[3] < pbox[3] - LIFT * ph or pbox[3] >= pmask.shape[0] - 3):
            return True
    return False


def frame_items(r: dict) -> tuple[list[dict], dict]:
    h, w, found = r["h"], r["w"], r["found"]
    walk, road, bins = (union(found, c, h, w) for c in ("sidewalk", "road", "bin"))
    people = [(d["box"], unrle(d["rle"], h, w)) for d in found if d["cls"] == "person" and d["score"] >= CTX_MIN]
    rivals = [(d["cls"], d["score"], unrle(d["rle"], h, w)) for d in found if d["cls"].startswith("x_")]
    items, taken = [], []
    for d in sorted((d for d in found if d["cls"] in WASTE), key=lambda d: -d["score"]):
        m = unrle(d["rle"], h, w)
        if any((m & t).sum() > 0.5 * min(m.sum(), t.sum()) for t in taken):
            continue
        taken.append(m)
        x0, y0, x1, y1 = d["box"]
        pad = max(4, (y1 - y0) // 5)
        base = np.zeros((h, w), bool)
        base[max(y1 - pad // 2, 0):min(y1 + pad, h), max(x0, 0):min(x1, w)] = True
        base &= ~m
        why = ("tiny" if m.sum() < MIN_AREA * h * w else
               "binned" if (m & bins).sum() > 0.5 * m.sum() else
               "lookalike" if any(s > d["score"] and (m & t).sum() > 0.5 * max(m.sum(), t.sum() * (c in SOLID)) for c, s, t in rivals) else
               "carried" if carried(d["box"], m, people) else "")
        items.append({"frame": r["frame"], "cls": d["cls"], "score": d["score"], "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                      "w": w, "h": h, "area": int(m.sum()), "dropped": why,
                      "ground": round(float((base & (walk | road)).sum() / max(base.sum(), 1)), 2),
                      "on_walk": round(float((base & walk).sum() / max(base.sum(), 1)), 2)})
    return items, {"frame": r["frame"], "walk_area": int(walk.sum()), "img_area": h * w, "people": len(people)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="full")
    a = ap.parse_args()
    items, stats = [], []
    for line in (OUT / "detections" / f"{a.run}.jsonl").open(encoding="utf-8"):
        i, s = frame_items(json.loads(line))
        items += i
        stats.append(s)
    suffix = "" if a.run == "full" else f"_{a.run}"
    df = pd.DataFrame(items)
    df.to_parquet(OUT / f"items{suffix}.parquet")
    pd.DataFrame(stats).to_parquet(OUT / f"frame_stats{suffix}.parquet")
    print(f"{len(stats)} frames, {len(df)} candidates")
    print(df.assign(dropped=df.dropped.replace("", "kept")).groupby(["cls", "dropped"]).size().unstack(fill_value=0))


if __name__ == "__main__":
    main()
