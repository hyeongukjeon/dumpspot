"""Pick the frames a person labels, without letting the model choose only easy ones.

Waste is rare, so frames are drawn from three strata by the model's best kept score (high, doubtful,
nothing found) and each carries its sampling weight, which lets evaluate.py undo the imbalance.
Whole sites go to either the tuning half or the test half, so a threshold is never judged on places it
was chosen on. Writes data/label_set.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from dumpspot.config import DATA, OUT

PLAN = {"high": 45, "doubt": 25, "none": 30}
HIGH, LOW = 0.5, 0.25
SEED = 20261215


def main() -> None:
    fr = pd.read_parquet(OUT / "frames.parquet")
    fr = fr[~fr.blurry]
    it = pd.read_parquet(OUT / "items.parquet")
    best = it[it.dropped == ""].groupby("frame")["score"].max()
    fr["best"] = fr["frame"].map(best).fillna(0)
    fr["stratum"] = np.select([fr.best >= HIGH, fr.best >= LOW], ["high", "doubt"], "none")

    # alternate sites, largest share of likely waste first, so both halves see a similar amount
    order = fr.groupby("code")["best"].apply(lambda s: (s >= HIGH).sum()).sort_values(ascending=False, kind="stable").index
    half = {c: "tune" if i % 4 in (0, 3) else "test" for i, c in enumerate(order)}
    fr["split"] = fr["code"].map(half)

    rng = np.random.default_rng(SEED)
    picks = []
    for (split, st), g in fr.groupby(["split", "stratum"]):
        want = PLAN[st] // 2 + (PLAN[st] % 2 if split == "test" else 0)
        g = g.sample(frac=1, random_state=int(rng.integers(1 << 31)))
        # spread over sources: neighbouring frames show the same bag
        g = g.assign(k=g.groupby("source").cumcount()).sort_values("k", kind="stable").head(want)
        picks.append(g.assign(weight=((fr.split == split) & (fr.stratum == st)).sum() / len(g)))
    out = pd.concat(picks).sample(frac=1, random_state=SEED)
    out[["frame", "split", "stratum", "weight"]].to_csv(DATA / "label_set.csv", index=False)
    print(fr.groupby(["split", "stratum"]).size().unstack())
    print(out.groupby(["split", "stratum"]).size().unstack(), len(out))


if __name__ == "__main__":
    main()
