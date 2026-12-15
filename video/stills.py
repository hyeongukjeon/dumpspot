"""Blurred street stills for the "what is not waste" part of the demo video, taken at full video size.

Usage: python video/stills.py        writes video/stills/<name>.jpg
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dumpspot.config import DATA, ROOT, STEP_S  # noqa: E402
from dumpspot.publish import PRIVATE, blur  # noqa: E402
from dumpspot.segment import Segmenter  # noqa: E402

STILLS = {"carried": ("261022_IMG_0033", 51), "scooter": ("261022_IMG_0051", 18), "sandbag": ("261026_IMG_0327", 33)}
man = pd.read_parquet(DATA / "manifest.parquet").set_index("id")
out = ROOT / "video" / "stills"
out.mkdir(exist_ok=True)
seg = Segmenter(PRIVATE)
for name, (src, i) in STILLS.items():  # ffmpeg's fps filter keeps the last image of each step
    raw = out / f"{name}_raw.png"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str((i + 1) * STEP_S - 0.03), "-i", man.loc[src, "path"], "-frames:v", "1", str(raw)], check=True)
    im = Image.open(raw).convert("RGB")
    Image.fromarray(blur(np.asarray(im), seg(im))[0]).save(out / f"{name}.jpg", quality=95)
    raw.unlink()
    print(name, im.size)
