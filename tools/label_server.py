"""Local labelling page for the validation set. Nothing leaves this machine.

The page never shows model output, so labels stay independent. Every answer is written straight to
data/labels.csv (frame ids and click positions only, no images).

Usage: python tools/label_server.py            then open http://localhost:8791
Needs: data/label_set.csv, written by python -m dumpspot.sample
"""
from __future__ import annotations

import csv
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SET, LABELS, FRAMES = ROOT / "data" / "label_set.csv", ROOT / "data" / "labels.csv", ROOT / "outputs" / "frames"
FIELDS = ["frame", "label", "points"]


def frames() -> list[str]:
    return [r["frame"] for r in csv.DictReader(SET.open(encoding="utf-8"))]


def labels() -> dict:
    if not LABELS.exists():
        return {}
    return {r["frame"]: {"label": r["label"], "points": json.loads(r["points"])} for r in csv.DictReader(LABELS.open(encoding="utf-8"))}


def save(all_labels: dict) -> None:
    tmp = LABELS.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        for k, v in all_labels.items():
            w.writerow({"frame": k, "label": v["label"], "points": json.dumps(v["points"])})
    tmp.replace(LABELS)


class Handler(BaseHTTPRequestHandler):
    def send(self, body: bytes, kind: str, code: int = 200) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path == "/":
            self.send((Path(__file__).parent / "label.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/state":
            self.send(json.dumps({"frames": frames(), "labels": labels()}).encode(), "application/json")
        elif self.path.startswith("/img/") and self.path[5:] in frames():
            self.send((FRAMES / f"{self.path[5:]}.jpg").read_bytes(), "image/jpeg")
        else:
            self.send(b"not found", "text/plain", 404)

    def do_POST(self) -> None:
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path != "/save" or d["frame"] not in frames() or d["label"] not in ("none", "waste", "unsure"):
            return self.send(b"bad request", "text/plain", 400)
        cur = labels()
        cur[d["frame"]] = {"label": d["label"], "points": [[round(float(x), 4), round(float(y), 4), str(t)] for x, y, t in d["points"]]}
        save(cur)
        self.send(b"{}", "application/json")

    def log_message(self, *args) -> None:
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8791
    print(f"http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
