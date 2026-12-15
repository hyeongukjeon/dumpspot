"""Step 2. Photos and evenly spaced video frames, resized, blurry frames dropped, each with a position.

Video positions are a straight line between the start GPS and the end photo ("approx"); walks without
an end photo keep only the start point ("start_only"). Writes outputs/frames/*.jpg and frames.parquet.
"""
from __future__ import annotations

import subprocess

import cv2
import numpy as np
import pandas as pd
from PIL import Image, ImageOps

from dumpspot.config import DATA, LONG_SIDE, OUT, STEP_S

BLUR_Q = 0.08   # drop a video frame when it is in the blurriest 8 % of its own walk ...
BLUR_MAX = 60   # ... and also blurry in absolute terms


def sharpness(path) -> float:
    g = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_GRAYSCALE)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def main() -> None:
    man = pd.read_parquet(DATA / "manifest.parquet")
    fdir = OUT / "frames"
    fdir.mkdir(parents=True, exist_ok=True)
    rows = []
    for r in man.itertuples():
        base = {"source": r.id, "kind": r.kind, "code": r.code, "area": r.area, "date": r.date, "loc": r.loc}
        if r.kind == "photo":
            dst = fdir / f"{r.id}.jpg"
            if not dst.exists():
                im = ImageOps.exif_transpose(Image.open(r.path)).convert("RGB")
                im.thumbnail((LONG_SIDE, LONG_SIDE))
                im.save(dst, quality=92)
            rows.append({**base, "frame": r.id, "t": 0.0, "lat": r.lat, "lon": r.lon})
            continue
        if not any(fdir.glob(f"{r.id}_f*.jpg")):
            subprocess.run(["ffmpeg", "-v", "error", "-i", r.path, "-vf",
                            f"fps=1/{STEP_S}:round=down,scale='if(gt(iw,ih),{LONG_SIDE},-2)':'if(gt(iw,ih),-2,{LONG_SIDE})'",
                            "-q:v", "2", "-start_number", "0", str(fdir / f"{r.id}_f%04d.jpg")], check=True)
        for f in sorted(fdir.glob(f"{r.id}_f*.jpg")):
            t = (int(f.stem[-4:]) + 0.5) * STEP_S
            s = min(t / r.duration_s, 1.0)
            lat, lon = (r.lat + s * (r.end_lat - r.lat), r.lon + s * (r.end_lon - r.lon)) if r.loc == "approx" else (r.lat, r.lon)
            rows.append({**base, "frame": f.stem, "t": t, "lat": lat, "lon": lon})
        print(r.id, r.code, len(rows), flush=True)
    df = pd.DataFrame(rows)
    df["sharp"] = [sharpness(fdir / f"{n}.jpg") for n in df.frame]
    q = df.groupby("source")["sharp"].transform(lambda s: s.quantile(BLUR_Q))
    df["blurry"] = (df.kind == "video") & (df.sharp < q) & (df.sharp < BLUR_MAX)
    df.to_parquet(OUT / "frames.parquet")
    print(df.groupby(["area", "kind"]).size().unstack(fill_value=0))
    print(f"frames {len(df)}, dropped as blurry {df.blurry.sum()} ({df.blurry.mean():.1%})")


if __name__ == "__main__":
    main()
