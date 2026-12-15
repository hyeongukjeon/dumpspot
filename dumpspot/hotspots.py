"""Step 5. Group repeated sightings, score each spot, and rank places.

One bag is seen in many consecutive frames, so kept items of the same source that are close in time and
position become one sighting, represented by its clearest frame. Sightings with a usable position are
then summed on a 50 m grid. Walks without an end point only count towards their area, never a cell.
Writes outputs/sightings.parquet and outputs/cells.parquet. Weights: docs/scoring.md.

Usage: python -m dumpspot.hotspots [--thr 0.5]
"""
from __future__ import annotations

import argparse
import json
import math

import pandas as pd

from dumpspot.config import OUT, metres
from dumpspot.items import SMALL

CELL_M = 50
GAP_S, GAP_M = 7.5, 15          # sightings further apart than this are separate
LAT0, LON0 = 37.40, 126.80      # grid origin, south-west of every walk
WEIGHTS = {"cover": 40, "count": 25, "pile": 20, "bulky": 15}


def family(cls: str) -> str:
    return "small" if cls in SMALL else "bulky" if cls == "furniture" else "bags"


def parts(cover: float, count: int, pile: bool, bulky: bool) -> dict:
    """Points per part. cover = waste pixels / sidewalk pixels, full marks at 10 %; count saturates at 6 items."""
    return {"cover": WEIGHTS["cover"] * min(cover / 0.10, 1), "count": WEIGHTS["count"] * min(count / 6, 1),
            "pile": WEIGHTS["pile"] * bool(pile), "bulky": WEIGHTS["bulky"] * bool(bulky)}


def score(*a) -> float:
    return round(sum(parts(*a).values()), 1)


def cell(lat: float, lon: float) -> tuple[int, int]:
    return int((lat - LAT0) * 111_320 // CELL_M), int((lon - LON0) * 111_320 * math.cos(math.radians(37.5)) // CELL_M)


def centre(iy: int, ix: int) -> tuple[float, float]:
    return LAT0 + (iy + 0.5) * CELL_M / 111_320, LON0 + (ix + 0.5) * CELL_M / (111_320 * math.cos(math.radians(37.5)))


def sightings(items: pd.DataFrame, frames: pd.DataFrame, stats: pd.DataFrame, thr: float) -> pd.DataFrame:
    it = items[(items.dropped == "") & (items.score >= thr)].copy()
    it["family"] = it["cls"].map(family)
    per = (it.groupby(["frame", "family"])
           .agg(n=("cls", "size"), area=("area", "sum"), best=("score", "max"), pile=("cls", lambda s: "bag_pile" in set(s)),
                classes=("cls", lambda s: ",".join(sorted(set(s)))))
           .reset_index().merge(frames, on="frame").merge(stats, on="frame"))
    # no clear sidewalk in view: compare with a fifth of the image instead of dividing by almost nothing
    per["cover"] = per["area"] / per[["walk_area"]].assign(m=per.img_area * 0.05).max(axis=1)
    out = []
    for (src, fam), g in per.sort_values("t").groupby(["source", "family"]):
        run: list = []
        for r in [*g.itertuples(), None]:
            if run and (r is None or r.t - run[-1].t > GAP_S or metres(run[-1].lat, run[-1].lon, r.lat, r.lon) > GAP_M):
                b = max(run, key=lambda x: x.best * math.sqrt(x.area))
                n, pile = max(x.n for x in run), any(x.pile for x in run) or (fam == "bags" and max(x.n for x in run) >= 3)
                out.append({"id": f"{src}_{fam}_{int(b.t * 10):05d}", "source": src, "kind": b.kind, "code": b.code, "place": b.place,
                            "date": b.date, "loc": b.loc, "lat": b.lat, "lon": b.lon, "family": fam, "frame": b.frame, "frames": len(run),
                            "n": n, "pile": pile, "best": b.best, "cover": round(b.cover, 4), "classes": b.classes,
                            "score": score(b.cover, n, pile, fam == "bulky")})
                run = []
            if r is not None:
                run.append(r)
    return pd.DataFrame(out)


def cells(s: pd.DataFrame, frames: pd.DataFrame) -> pd.DataFrame:
    pos = frames[frames["loc"] != "start_only"].copy()
    pos["cell"] = [cell(a, b) for a, b in zip(pos.lat, pos.lon)]
    seen = pos.groupby("cell").agg(frames=("frame", "size"), days=("date", "nunique"), place=("area", "first"))
    s = s[s["loc"] != "start_only"].copy()
    s["cell"] = [cell(a, b) for a, b in zip(s.lat, s.lon)]
    agg = s.groupby("cell").agg(sightings=("id", "size"), top=("score", "max"), total=("score", "sum"),
                                dirty_days=("date", "nunique"), piles=("pile", "sum"))
    c = seen.join(agg).fillna({"sightings": 0, "top": 0, "total": 0, "dirty_days": 0, "piles": 0})
    # worst single sighting plus half of everything else there
    c["hot"] = (c["top"] + 0.5 * (c["total"] - c["top"])).round(1)
    c["lat"], c["lon"] = zip(*[centre(*k) for k in c.index])
    c["cell"] = [f"{a}_{b}" for a, b in c.index]
    return c.reset_index(drop=True).sort_values("hot", ascending=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--thr", type=float, default=0.5)
    a = ap.parse_args()
    fr = pd.read_parquet(OUT / "frames.parquet")
    fr = fr[~fr.blurry].rename(columns={"area": "place"})
    s = sightings(pd.read_parquet(OUT / "items.parquet"), fr, pd.read_parquet(OUT / "frame_stats.parquet"), a.thr)
    c = cells(s, fr.rename(columns={"place": "area"}))
    s.to_parquet(OUT / "sightings.parquet")
    c.to_parquet(OUT / "cells.parquet")
    (OUT / "run.json").write_text(json.dumps({"threshold": a.thr}))
    print(f"{len(s)} sightings, {int((c.sightings > 0).sum())} of {len(c)} walked cells have waste")
    print(s.groupby("family").size().to_string())
    print(c.head(15).to_string())


if __name__ == "__main__":
    main()
