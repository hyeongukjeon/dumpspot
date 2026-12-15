"""Compare detections with the hand labels and write docs/evaluation.md.

Frame level: does the frame contain waste on the ground? Recall uses sampling weights, because most
frames without detections were never labelled. Click level: does a labelled item have a detection on it?
The threshold is chosen on the tuning sites (best weighted F1) and reported on the test sites only.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from dumpspot.config import DATA, OUT, ROOT

GRID = np.round(np.arange(0.25, 0.91, 0.05), 2)


def pr(g: pd.DataFrame, thr: float) -> dict:
    hit, true, w = g["best"] >= thr, g["label"] == "waste", g["weight"]
    tp, fp, fn = w[hit & true].sum(), w[hit & ~true].sum(), w[~hit & true].sum()
    p, r = tp / (tp + fp) if tp + fp else float("nan"), tp / (tp + fn) if tp + fn else float("nan")
    return {"thr": thr, "precision": p, "recall": r, "f1": 2 * p * r / (p + r) if p + r else 0.0}


def clicks(g: pd.DataFrame, items: pd.DataFrame, thr: float, kind: str) -> tuple[int, int]:
    found = total = 0
    for r in g[g.label == "waste"].itertuples():
        boxes = items[(items.frame == r.frame) & (items.score >= thr)]
        for x, y, k in json.loads(r.points):
            if k != kind:
                continue
            total += 1
            px, py = x * boxes.w, y * boxes.h
            m = 0.01 * boxes.w  # a click may land just beside a small item
            found += bool(((boxes.x0 - m <= px) & (px <= boxes.x1 + m) & (boxes.y0 - m <= py) & (py <= boxes.y1 + m)).any())
    return found, total


def interval(g: pd.DataFrame, thr: float, key: str, n: int = 2000) -> tuple[float, float]:
    rng = np.random.default_rng(1)
    v = [pr(g.iloc[rng.integers(0, len(g), len(g))], thr)[key] for _ in range(n)]
    return tuple(np.nanpercentile(v, [2.5, 97.5]))


def main() -> None:
    s, l = pd.read_csv(DATA / "label_set.csv"), pd.read_csv(DATA / "labels.csv")
    items = pd.read_parquet(OUT / "items.parquet")
    items = items[items.dropped == ""]
    d = s.merge(l, on="frame")
    unsure = int((d.label == "unsure").sum())
    d = d[d.label != "unsure"]
    # frames drawn but not labelled, or unsure: the rest of their stratum stands in for them
    key = ["split", "stratum"]
    size = s.groupby(key)["weight"].sum()
    d["weight"] = [size[k] / n for k, n in zip(zip(d["split"], d["stratum"]), d.groupby(key)["frame"].transform("size"))]
    d["best"] = d["frame"].map(items.groupby("frame")["score"].max()).fillna(0)
    tune, test = d[d.split == "tune"], d[d.split == "test"]
    curve = pd.DataFrame([pr(tune, t) for t in GRID])
    thr = float(curve.loc[curve.f1.idxmax(), "thr"])
    res = pr(test, thr)
    ci = {k: interval(test, thr, k) for k in ("precision", "recall")}
    small, big = clicks(test, items, thr, "small"), clicks(test, items, thr, "pile")
    lines = ["# Evaluation", "", f"{len(d)} frames labelled by hand without seeing model output ({unsure} unsure, left out; {len(s) - len(s.merge(l, on='frame'))} drawn but not labelled): "
             f"{len(tune)} from tuning sites, {len(test)} from test sites. No site is in both.", "",
             f"Threshold chosen on tuning sites: **{thr:.2f}**", "", "The filter rules (carried, look-alike, ballast, off the ground) were set earlier by looking at unlabelled detections from all sites, so only the threshold is fully held out.", "", "## Test sites", "", "| Measure | Value | 95 % interval |", "|---|---|---|",
             f"| Frame precision | {res['precision']:.2f} | {ci['precision'][0]:.2f} to {ci['precision'][1]:.2f} |",
             f"| Frame recall (weighted) | {res['recall']:.2f} | {ci['recall'][0]:.2f} to {ci['recall'][1]:.2f} |",
             f"| Bags, boxes and large items found | {big[0]} of {big[1]} | |", f"| Small litter found | {small[0]} of {small[1]} | |",
             "", "## Threshold curve, tuning sites", "", "| Threshold | Precision | Recall | F1 |", "|---|---|---|---|"]
    lines += [f"| {r.thr:.2f} | {r.precision:.2f} | {r.recall:.2f} | {r.f1:.2f} |" for r in curve.itertuples()]
    (ROOT / "docs" / "evaluation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / "evaluation.json").write_text(json.dumps({"threshold": thr, "n_test": len(test), "n_tune": len(tune), **{k: round(float(res[k]), 3) for k in ("precision", "recall")},
                                                     "big": big, "small": small}), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
