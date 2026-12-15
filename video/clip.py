"""Demo video footage: short stretches of the walks, blurred, with and without the detected waste.

Runs the same prompts and filters as the app on every second frame and the privacy prompts on every
frame. A blurred area stays blurred for a few frames before and after it was found, so a face cannot
slip through when one frame is missed. Writes video/clips/<name>_plain.mp4 and <name>_mask.mp4.

Usage: python video/clip.py [name ...]
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dumpspot.config import DATA, ROOT  # noqa: E402
from dumpspot.items import frame_items  # noqa: E402
from dumpspot.publish import PRIVATE  # noqa: E402
from dumpspot.segment import EXTRA, PROMPTS, Segmenter, unrle  # noqa: E402

CLIPS = {  # name: (source, start s, length s)
    "mokdong": ("261026_IMG_0317", 166.0, 7.5),
    "gasan": ("261022_IMG_0084", 99.0, 7.0),
    "seocho": ("261116_IMG_2126", 177.5, 7.0),
    "sangam": ("261030_IMG_0585", 53.0, 8.0),
    "crowd": ("261026_IMG_0378", 163.0, 5.5),
}
PLAIN_ONLY = {"crowd"}   # shown only for the blurring
FPS, KEEP, THR = 30, 6, 0.30
W, H = 1920, 1080
OUT = ROOT / "video" / "clips"


def private_mask(found: list[dict], h: int, w: int) -> np.ndarray:
    m = np.zeros((h, w), np.uint8)
    for d in found:
        x0, y0, x1, y1 = d["box"]
        part = unrle(d["rle"], h, w)
        if d["cls"] == "person":
            part[y0 + max(int((y1 - y0) * 0.22), 6):] = False
        else:
            part[max(y0, 0):y1, max(x0, 0):x1] = True
        g = max(3, int(0.25 * min(x1 - x0, y1 - y0)))
        m |= cv2.dilate(part.astype(np.uint8), np.ones((2 * g + 1, 2 * g + 1), np.uint8))
    return m


def writer(path: Path):
    return subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                             "-c:v", "libx264", "-crf", "16", "-preset", "medium", "-pix_fmt", "yuv420p", "-g", "15", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)


def main() -> None:
    names = sys.argv[1:] or list(CLIPS)
    man = pd.read_parquet(DATA / "manifest.parquet").set_index("id")
    waste = Segmenter({**PROMPTS, **EXTRA})
    private = copy.copy(waste)   # same model, other prompts: two copies do not fit in 8 GB
    private.prompts = PRIVATE
    tok = waste.proc(text=[p for _, p in PRIVATE.values()], return_tensors="pt", padding=True)
    private.ids, private.att = tok["input_ids"].to(waste.device), tok["attention_mask"].to(waste.device)
    OUT.mkdir(exist_ok=True)
    for name in names:
        src, t0, dur = CLIPS[name]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t0), "-i", man.loc[src, "path"], "-t", str(dur), "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                            "-q:v", "2", f"{tmp}/%04d.jpg"], check=True)
            files = sorted(Path(tmp).glob("*.jpg"))
            priv, masks, counts, log = [], [], [], []
            for i, f in enumerate(files):
                im = Image.open(f).convert("RGB").resize((1280, 720), Image.LANCZOS)
                priv.append(private_mask(private(im), 720, 1280))
                if i % 2 == 0 and name not in PLAIN_ONLY:
                    found = waste(im)
                    items, _ = frame_items({"frame": f.stem, "w": 1280, "h": 720, "found": found})
                    m, n = np.zeros((720, 1280), bool), 0
                    for k in items:
                        if not k["dropped"] and k["score"] >= THR:
                            hit = next(d for d in found if d["cls"] == k["cls"] and d["score"] == k["score"] and d["box"] == [k["x0"], k["y0"], k["x1"], k["y1"]])
                            m |= unrle(hit["rle"], 720, 1280)
                            n += 1
                    log.append({"t": round(t0 + i / FPS, 2), "n": n, "classes": sorted(k["cls"] for k in items if not k["dropped"] and k["score"] >= THR)})
                elif name in PLAIN_ONLY:
                    m = np.zeros((720, 1280), bool)
                masks.append(m if i % 2 == 0 else None)
            # odd frames: move the last mask by the camera shift
            grey = [cv2.resize(cv2.imread(str(f), 0), (640, 360)).astype(np.float32) for f in files]
            for i in range(len(files)):
                if masks[i] is None:
                    (dx, dy), _ = cv2.phaseCorrelate(grey[i - 1], grey[i])
                    masks[i] = cv2.warpAffine(masks[i - 1].astype(np.uint8), np.float32([[1, 0, dx * 2], [0, 1, dy * 2]]), (1280, 720)).astype(bool)
            plain, over = writer(OUT / f"{name}_plain.mp4"), writer(OUT / f"{name}_mask.mp4")
            for i, f in enumerate(files):
                img = cv2.cvtColor(cv2.imread(str(f)), cv2.COLOR_BGR2RGB)
                p = cv2.resize(np.maximum.reduce(priv[max(0, i - KEEP):i + KEEP + 1]) * 255, (W, H)).astype(np.float32) / 255
                p = cv2.GaussianBlur(p, (21, 21), 0)[..., None]
                p = np.minimum(p * 2, 1)
                soft = cv2.GaussianBlur(cv2.resize(cv2.resize(img, (W // 40, H // 40), interpolation=cv2.INTER_AREA), (W, H), interpolation=cv2.INTER_CUBIC), (61, 61), 0)
                img = (img * (1 - p) + soft * p).astype(np.uint8)
                plain.stdin.write(img.tobytes())
                # steady the outline: a pixel counts when most neighbouring frames agree
                near = masks[max(0, i - 2):i + 3]
                m = (np.sum(near, 0) * 2 >= len(near)).astype(np.uint8)
                m = cv2.resize(m * 255, (W, H), interpolation=cv2.INTER_LINEAR) > 127
                o = img.astype(np.float32)
                o[m] = o[m] * 0.42 + np.array([245, 183, 0]) * 0.58
                edge = cv2.dilate(m.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool) & ~m
                o[edge] = 255
                over.stdin.write(o.astype(np.uint8).tobytes())
            for w in (plain, over):
                w.stdin.close()
                w.wait()
            (OUT / f"{name}.json").write_text(json.dumps(log))
            print(name, len(files), "frames, items per frame", [x["n"] for x in log][::8], flush=True)


if __name__ == "__main__":
    main()
