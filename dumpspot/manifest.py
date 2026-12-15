"""Step 1. One row per original photo or video, joined with its shooting log.

Only original JPG files in photo folders and MOV files in video folders are listed, and only
capture metadata is kept from the logs (time, position, accuracy). Writes data/manifest.parquet.
"""
from __future__ import annotations

import csv
import io
import subprocess

import pandas as pd

from dumpspot.config import AREAS, DATA, END_PHOTO_S, SITEDATA, SPEED, metres, walk_code


def read_log(path) -> dict:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp949")
    return {(r["폴더"], r["파일"].upper()): {
        "clock": r["촬영시각"], "lat": r["위도"], "lon": r["경도"], "accuracy_m": r.get("위치정확도_m") or None,
    } for r in csv.DictReader(io.StringIO(text))}


def duration(path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def build() -> pd.DataFrame:
    rows, unlogged, missing = [], [], []
    for day in sorted(SITEDATA.glob("* Video Data")):
        logs = list(day.glob("* 촬영 기록표.csv"))
        if not logs:
            print(f"{day.name}: no shooting log, skipped")
            continue
        log = read_log(logs[0])
        seen = set()
        for sub, ext, kind in (("사진", ".jpg", "photo"), ("영상", ".mov", "video")):
            for f in sorted(day.glob(f"*/{sub}/**/*")):
                if f.suffix.lower() != ext or any(p.startswith("_") for p in f.relative_to(day).parts):
                    continue
                key = (f.relative_to(day).parts[0], f.name.upper())
                if key not in log:
                    unlogged.append(str(f.relative_to(SITEDATA)))
                    continue
                seen.add(key)
                code = walk_code(key[0])
                date = f"20{day.name[:2]}-{day.name[2:4]}-{day.name[4:6]}"
                rows.append({"id": f"{day.name[:6]}_{f.stem}", "kind": kind, "path": str(f), "code": code,
                             "area": AREAS[code], "date": date, "taken": f"{date} {log[key]['clock']}",
                             "lat": log[key]["lat"], "lon": log[key]["lon"], "accuracy_m": log[key]["accuracy_m"],
                             "duration_s": duration(f) if kind == "video" else None})
        missing += [f"{day.name}: {k[1]}" for k in log if k not in seen]
    df = pd.DataFrame(rows)
    df["taken"] = pd.to_datetime(df["taken"])
    for c in ("lat", "lon", "accuracy_m", "duration_s"):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    # where each walk ended: the first photo taken right after the video stopped
    df[["end_lat", "end_lon", "walk_m"]] = float("nan")
    df["loc"] = df["kind"].map({"photo": "gps", "video": "start_only"})
    photos = df[(df.kind == "photo") & df.lat.notna()].sort_values("taken")
    for i, v in df[df.kind == "video"].iterrows():
        end = v.taken + pd.Timedelta(seconds=v.duration_s)
        near = photos[(photos.taken >= end - pd.Timedelta(seconds=3)) & (photos.taken <= end + pd.Timedelta(seconds=END_PHOTO_S))]
        if near.empty:
            continue
        p = near.iloc[0]
        d = metres(v.lat, v.lon, p.lat, p.lon)
        if SPEED[0] <= d / v.duration_s <= SPEED[1]:
            df.loc[i, ["end_lat", "end_lon", "walk_m", "loc"]] = [p.lat, p.lon, d, "approx"]
    print(f"\nnot in a log: {len(unlogged)} {unlogged[:8]}\nlogged but no original: {len(missing)} {missing[:8]}")
    return df


if __name__ == "__main__":
    DATA.mkdir(exist_ok=True)
    df = build()
    df.to_parquet(DATA / "manifest.parquet")
    print(df.groupby("kind").agg(n=("id", "size"), no_gps=("lat", lambda s: s.isna().sum()), hours=("duration_s", lambda s: s.sum() / 3600)))
    print(df[df.kind == "video"]["loc"].value_counts().to_string())
    print(df.groupby(["area", "kind"]).size().unstack(fill_value=0))
    print("duplicate ids:", df.id.duplicated().sum())
