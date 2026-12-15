"""Step 3. Segment waste, its surroundings and look-alikes with SAM 3 text prompts.

Each image is encoded once, then queried once per prompt. Every instance is kept with its score from
a low floor, so the working threshold can be chosen later on labelled frames without re-running.
Writes one JSON line per frame (masks as COCO-style RLE) to outputs/detections/<run>.jsonl.

--extra asks a second set of prompts, only on frames where the first pass found possible waste, and
writes outputs/detections/<run>_extra.jsonl.

Usage: python -m dumpspot.segment [--sample N] [--run NAME] [--extra]
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import pandas as pd
import torch
from PIL import Image
from transformers import Sam3Model, Sam3Processor

from dumpspot.config import OUT

MODEL_ID = "facebook/sam3"
FLOOR = 0.25  # instances below this are never stored

# key -> (group, prompt)
PROMPTS = {
    "bag": ("waste", "garbage bag"),
    "bag_pile": ("waste", "pile of garbage bags"),
    "cardboard": ("waste", "discarded cardboard box"),
    "furniture": ("waste", "discarded furniture"),
    "styrofoam": ("waste", "styrofoam box"),
    "litter": ("waste", "litter on the ground"),
    "bottle": ("waste", "plastic bottle"),
    "cup": ("waste", "disposable cup"),
    "can": ("waste", "drink can"),
    "bin": ("context", "trash bin"),
    "sidewalk": ("context", "sidewalk"),
    "road": ("context", "road"),
    "person": ("context", "person"),
    # look-alikes: asked only so that they can outbid a waste prompt on the same pixels
    "x_cabinet": ("lookalike", "electrical cabinet"),
    "x_bench": ("lookalike", "bench"),
    "x_planter": ("lookalike", "planter"),
    "x_sandbag": ("lookalike", "sandbag"),
    "x_cart": ("lookalike", "hand cart"),
    "x_manhole": ("lookalike", "manhole cover"),
    "x_leaves": ("lookalike", "fallen leaves"),
    "x_handbag": ("lookalike", "handbag"),
}
# second pass: things that explain away a bag or box once it has been found
EXTRA = {
    "x_cover": ("lookalike", "motorcycle cover"),
    "x_tarp": ("lookalike", "tarpaulin"),
    "cone": ("context", "traffic cone"),
    "sign": ("context", "folding sign board"),
    "truck": ("context", "truck"),
}
BATCH = 7  # prompts per pass; fits in 8 GB


def rle(mask: np.ndarray) -> list[int]:
    """Run lengths in row-major order, starting with the run of zeros."""
    flat = mask.ravel()
    edges = np.flatnonzero(flat[1:] != flat[:-1]) + 1
    runs = np.diff(np.concatenate([[0], edges, [flat.size]])).tolist()
    return [0, *runs] if flat[0] else runs


def unrle(runs: list[int], h: int, w: int) -> np.ndarray:
    vals = np.zeros(len(runs), bool)
    vals[1::2] = True
    return np.repeat(vals, runs).reshape(h, w)


class Segmenter:
    def __init__(self, prompts: dict = PROMPTS) -> None:
        self.prompts = prompts
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
        self.proc = Sam3Processor.from_pretrained(MODEL_ID)
        self.model = Sam3Model.from_pretrained(MODEL_ID, dtype=self.dtype).to(self.device).eval()
        tok = self.proc(text=[p for _, p in prompts.values()], return_tensors="pt", padding=True)
        self.ids, self.att = tok["input_ids"].to(self.device), tok["attention_mask"].to(self.device)

    @staticmethod
    def repeat(vision, n: int):
        """The same image features, once per prompt."""
        def grow(v):
            if torch.is_tensor(v):
                return v.expand(n, *v.shape[1:]) if v.shape[0] == 1 else v
            return type(v)(grow(x) for x in v) if isinstance(v, (list, tuple)) else v
        return type(vision)(**{k: grow(v) for k, v in vision.items()})

    @torch.inference_mode()
    def __call__(self, image: Image.Image) -> list[dict]:
        x = self.proc(images=image, return_tensors="pt")
        vision = self.model.get_vision_features(pixel_values=x["pixel_values"].to(self.device, self.dtype))
        found = []
        keys = list(self.prompts)
        for i in range(0, len(keys), BATCH):
            ids = self.ids[i:i + BATCH]
            res = self.model(vision_embeds=self.repeat(vision, len(ids)), input_ids=ids, attention_mask=self.att[i:i + BATCH])
            posts = self.proc.post_process_instance_segmentation(
                res, threshold=FLOOR, mask_threshold=0.5, target_sizes=[(image.height, image.width)] * len(ids))
            for key, post in zip(keys[i:i + BATCH], posts):
                for s, b, m in zip(post["scores"].float().tolist(), post["boxes"].float().tolist(), post["masks"].bool().cpu().numpy()):
                    if m.any():
                        found.append({"cls": key, "score": round(s, 3), "box": [round(v) for v in b], "area": int(m.sum()), "rle": rle(m)})
        return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", type=int, help="spread this many frames evenly over all sources")
    ap.add_argument("--run", default="full")
    ap.add_argument("--extra", action="store_true")
    a = ap.parse_args()
    fr = pd.read_parquet(OUT / "frames.parquet")
    fr = fr[~fr.blurry].sort_values(["source", "t"]).reset_index(drop=True)
    if a.sample:
        fr = fr.iloc[np.linspace(0, len(fr) - 1, a.sample).round().astype(int)]
    path = OUT / "detections" / f"{a.run}.jsonl"
    if a.extra:
        waste = {k for k, (g, _) in PROMPTS.items() if g == "waste"} - {"furniture"}
        rows = (json.loads(line) for line in path.open(encoding="utf-8"))
        fr = fr[fr.frame.isin({r["frame"] for r in rows if any(d["cls"] in waste for d in r["found"])})]
        path = path.with_stem(f"{a.run}_extra")
    path.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(line)["frame"] for line in path.open(encoding="utf-8")} if path.exists() else set()
    todo = [f for f in fr.frame if f not in done]
    print(f"{len(todo)} frames to do, {len(done)} done", flush=True)
    seg, t0 = Segmenter(EXTRA if a.extra else PROMPTS), time.time()
    with path.open("a", encoding="utf-8") as out:
        for n, name in enumerate(todo, 1):
            im = Image.open(OUT / "frames" / f"{name}.jpg").convert("RGB")
            out.write(json.dumps({"frame": name, "w": im.width, "h": im.height, "found": seg(im)}) + "\n")
            out.flush()
            if n % 25 == 0 or n == len(todo):
                print(f"{n}/{len(todo)}  {(time.time() - t0) / n:.2f} s/frame", flush=True)


if __name__ == "__main__":
    main()
