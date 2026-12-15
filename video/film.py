"""Builds the demo video as a HyperFrames project from real material only.

Inputs: video/clips (street footage), video/stills, video/rec (screen recordings of the app),
video/audio (narration and score), web/frames (published cutouts). Output: video/hf/index.html.

Usage: python video/film.py
"""
import json
import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
V, HF = ROOT / "video", ROOT / "video" / "hf"
A = HF / "assets"
NM = ROOT.parent / "Codegeist-StreetDesk" / "video" / "node_modules"
for d in ("v", "i", "a", "fonts"):
    (A / d).mkdir(parents=True, exist_ok=True)
D = json.loads((V / "audio" / "durations.json").read_text(encoding="utf-8"))
M = json.loads((V / "rec" / "marks.json").read_text())
EV = json.loads((ROOT / "outputs" / "evaluation.json").read_text())

# ---- clock: the narration decides ----
PAD = {"s1": (1.2, .5), "s2": (.3, .7), "s3": (.5, .6), "s4": (.5, .8), "s5": (.4, .9), "s6": (.5, .7), "s7": (.4, 1.2), "s8": (.5, 1.1), "s9": (.4, .6), "s10": (.6, 4.6)}
T, t = {}, 0.0
for k, (a, b) in PAD.items():
    T[k] = {"in": t, "say": t + a, "out": t + a + D[k]["duration"] + b, "cue": [t + a + c[0] for c in D[k]["cues"]], "cues": [(t + a + c[0], t + a + c[1], c[2]) for c in D[k]["cues"]]}
    t = T[k]["out"]
TOTAL = round(t, 2)
html, js, n = [], [], 0


def uid(p):
    global n
    n += 1
    return f"{p}{n}"


def media(src: Path, kind: str) -> str:
    dst = A / kind / src.name
    shutil.copy(src, dst)
    return f"assets/{kind}/{src.name}"


def video(src, start, end, media_start=0.0, rate=1.0, z=1, zoom=None, reveal=None):
    """zoom: list of (time, scale, x %, y %) keyframes; reveal: time at which a wipe from the left shows this layer."""
    w, v = uid("w"), uid("v")
    html.append(f'<div id="{w}" class="layer" style="z-index:{z}"><video id="{v}" class="clip" src="{media(src, "v")}" muted playsinline data-start="{start:.3f}" data-duration="{end - start:.3f}" '
                f'data-media-start="{media_start:.3f}" data-playback-rate="{rate:.3f}" data-track-index="0"></video></div>')
    if reveal:
        js.append(f'tl.fromTo("#{w}",{{clipPath:"inset(0 100% 0 0)"}},{{clipPath:"inset(0 0% 0 0)",duration:.9,ease:"power2.inOut"}},{reveal:.3f});')
    camera(w, start, zoom)
    return w


def camera(w, start, zoom):
    """Keyframes (time, scale, x %, y %): the point x, y moves to the middle, never showing past an edge."""
    prev = None
    for at, k, x, y in zoom or []:
        lim = (k - 1) * 50
        pos = [max(-lim, min(lim, (50 - v) * k)) for v in (x, y)]
        to = f"scale:{k},xPercent:{pos[0]:.2f},yPercent:{pos[1]:.2f}"
        if prev is None:
            js.append(f'tl.set("#{w}",{{{to}}},{max(at - .01, 0):.3f});')
        else:
            js.append(f'tl.to("#{w}",{{{to},duration:{at - prev:.3f},ease:"{"none" if at - prev > 2.5 else "power3.inOut"}"}},{prev:.3f});')
        prev = at


def image(src, start, end, z=1, zoom=None, extra=""):
    w = uid("w")
    html.append(f'<div id="{w}" class="layer clip" data-start="{start:.3f}" data-duration="{end - start:.3f}" data-track-index="0" style="z-index:{z}"><div id="{w}c" class="layer"><img src="{media(src, "i")}" alt="">{extra}</div></div>')
    camera(w + "c", start, zoom)
    return w + "c"


def block(cls, inner, start, end, z=20, enter="y", style="", track=3):
    b = uid("b")
    html.append(f'<div id="{b}" class="clip {cls}" data-start="{start:.3f}" data-duration="{end - start:.3f}" data-track-index="{track}" style="z-index:{z};{style}"><div id="{b}i">{inner}</div></div>')
    if enter == "y":
        js.append(f'tl.fromTo("#{b}i",{{opacity:0,y:22}},{{opacity:1,y:0,duration:.45,ease:"power3.out"}},{start:.3f});')
    elif enter == "x":
        js.append(f'tl.fromTo("#{b}i",{{opacity:0,x:-40}},{{opacity:1,x:0,duration:.45,ease:"power3.out"}},{start:.3f});')
    return b


def place(name, when, start, end):
    block("place", f"<b>{name}</b><span>{when}</span>", start, end, enter="x")


SFX = []


def sound(kind, at):
    sr, rng = 44100, np.random.default_rng(int(at * 100))
    if kind == "click":
        x = np.diff(rng.normal(0, 1, int(.02 * sr)), prepend=0) * np.exp(-np.linspace(0, 9, int(.02 * sr))) * .25
        lead = 0
    else:
        k = int(.75 * sr)
        x = np.convolve(rng.normal(0, 1, k), np.ones(48) / 48, "same") * np.concatenate([np.linspace(0, 1, k // 2) ** 2, np.exp(-np.linspace(0, 6, k - k // 2))]) * .5
        lead = .37
    p = A / "a" / f"{kind}{len(SFX)}.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    SFX.append((max(0, at - lead), len(x) / sr, p.name))


def strip(at):
    """The tactile paving strip sweeps across on a change of chapter."""
    s = uid("st")
    html.append(f'<div id="{s}" class="clip strip" data-start="{at - .4:.3f}" data-duration=".84" data-track-index="6" style="z-index:60" data-layout-ignore><div id="{s}i"></div></div>')
    js.append(f'tl.fromTo("#{s}i",{{xPercent:-101}},{{xPercent:101,duration:.8,ease:"power2.inOut"}},{at - .4:.3f});')
    sound("whoosh", at)


# ---- 1-2 street ----
s = T["s1"]
video(V / "clips/mokdong_plain.mp4", 0, s["out"], 0, 7.4 / s["out"])
video(V / "clips/mokdong_mask.mp4", 0, s["out"], 0, 7.4 / s["out"], z=2, reveal=s["cue"][3] - .2)
place("Mokdong, Yangcheon-gu", "Monday 26 October, 13:20", .5, s["out"])
s = T["s2"]
cut = s["cue"][1] - .1
video(V / "clips/seocho_mask.mp4", s["in"], cut, 4.4, 1)
place("Seocho, Seocho-gu", "Monday 16 November, 14:19", s["in"] + .1, cut)
video(V / "clips/gasan_mask.mp4", cut, s["out"], 1.6, min(1, 5.3 / (s["out"] - cut)))
place("Gasan, Geumcheon-gu", "Thursday 22 October, 13:51", cut + .1, s["out"])

# ---- 3 name, list ----
s = T["s3"]
strip(s["in"])
card_end = s["cue"][1] - .1
cuts = "".join(f'<img src="{media(ROOT / "web/frames" / f"{c}_cut.webp", "i")}" alt="">' for c in ("s002_bags", "s004_bags", "s009_bags", "s013_bags", "s027_bags", "s005_bags"))
b = block("title", f"<h1>DumpSpot</h1><div class='row'>{cuts}</div>", s["in"], card_end, z=10, enter="")
js.append(f'tl.fromTo("#{b}i h1",{{y:60,opacity:0}},{{y:0,opacity:1,duration:.5,ease:"power4.out"}},{s["in"] + .15:.3f});')
js.append(f'tl.fromTo("#{b}i .row img",{{y:90,opacity:0}},{{y:0,opacity:1,duration:.5,stagger:.07,ease:"back.out(1.5)"}},{s["in"] + .35:.3f});')
video(V / "rec/list.mp4", card_end, s["out"], 1.0, (M["list"]["end"] - 1.4) / (s["out"] - card_end))

# ---- 4 map, detail ----
s = T["s4"]
open_at = s["cue"][1] + .35                       # "Open one"
video(V / "rec/map.mp4", s["in"], open_at - .1, .6, 1.0, zoom=[(s["in"], 1, 50, 50), (s["cue"][0] + 1.5, 1.0, 50, 50), (s["cue"][0] + 3.0, 1.45, 60, 55)])
sound("click", s["in"] + M["map"]["click"] - .6)
d0 = open_at - .1                                # cut straight from the markers to the open panel
off = M["detail"]["open"] + .35
late, why = s["cue"][2], s["cue"][3]
video(V / "rec/detail.mp4", d0, late + 1.2, off, 1.0, zoom=[(d0, 1, 50, 50), (d0 + 1.3, 1, 50, 50), (d0 + 2.3, 1.4, 67, 44)])
video(V / "rec/detail.mp4", late + 1.2, why, M["detail"]["rule"] - .9, 1.0, zoom=[(late + 1.2, 1.4, 67, 44), (late + 2.4, 1.7, 71, 69)])
video(V / "rec/detail.mp4", why, s["out"], M["detail"]["why"] + .3, 1.0, zoom=[(why, 1.7, 71, 69), (why + .4, 1.7, 71, 69), (why + 1.6, 1.5, 69, 70)])

# ---- 5 brief ----
s = T["s5"]
video(V / "rec/brief.mp4", s["in"], s["out"], 0, min(1.0, M["brief"]["end"] / (s["out"] - s["in"])), zoom=[(s["in"], 1.15, 50, 50), (s["out"], 1.28, 50, 48)])
r5 = min(1.0, M["brief"]["end"] / (s["out"] - s["in"]))
sound("click", s["in"] + M["brief"]["csv"] / r5)

# ---- 6 prompts ----
s = T["s6"]
strip(s["in"])
c = s["cue"]
video(V / "clips/sangam_plain.mp4", s["in"], c[3] - .05, .3, 5.6 / (c[3] - s["in"]))
video(V / "clips/sangam_mask.mp4", s["in"], c[3] - .05, .3, 5.6 / (c[3] - s["in"]), z=2, reveal=c[2] - .15)
video(V / "clips/seocho_mask.mp4", c[3] - .05, c[4] - .05, 5.0, 1)
image(ROOT / "web/frames/s061.webp", c[4] - .05, s["out"], zoom=[(c[4] - .05, 1.5, 74, 80), (s["out"], 1.9, 78, 84)], extra=f'<img src="{media(ROOT / "web/frames/s061_small_mask.webp", "i")}" alt="">')
block("place", "<b>SAM 3</b><span>No training, only words</span>", s["in"] + .6, s["out"], z=22, enter="x", track=8)
for i, w in enumerate(("garbage bag", "discarded cardboard box", "litter on the ground")):
    at = c[2 + i] + .05
    block("ask", f"<span>{w}</span>", at, s["out"], z=22, enter="x", style=f"top:{262 + i * 92}px", track=3 + i)

# ---- 7 look-alikes ----
s = T["s7"]
c = s["cue"]
asks = "bench,sandbag,electrical cabinet,planter,handbag,hand cart,manhole cover,fallen leaves,traffic cone,truck".split(",")
b = block("board", "<h2>What is not waste?</h2><div class='pills'>" + "".join(f"<span>{w}</span>" for w in asks) + "</div>", s["in"], c[1] - .1, z=10)
js.append(f'tl.fromTo("#{b}i .pills span",{{opacity:0,y:18}},{{opacity:1,y:0,duration:.3,stagger:.12,ease:"power2.out"}},{s["in"] + .5:.3f});')
for name, box, zm, cx, cy, label, a, e in (("carried", (472, 576, 572, 704), 2.4, 41, 92, "Carried by a person", c[1], c[2]), ("scooter", (34, 372, 192, 472), 1.7, 27, 55, "On a scooter, not on the ground", c[2], c[3]), ("sandbag", (152, 510, 220, 536), 2.0, 22, 66, "Holding down a traffic cone", c[3], c[4])):
    x0, y0, x1, y1 = box
    mark = f'<i class="no" style="left:{x0 / 12.8:.2f}%;top:{y0 / 7.2:.2f}%;width:{(x1 - x0) / 12.8:.2f}%;height:{(y1 - y0) / 7.2:.2f}%"></i>'
    image(V / f"stills/{name}.jpg", a - .1, e - .1, zoom=[(a - .1, zm, cx, cy), (e - .1, zm + .25, cx, cy)], extra=mark)
    block("verdict", f"<b>Not waste</b><span>{label}</span>", a + .5, e - .1, z=22, enter="x")
m0 = c[4] - .1
b = block("board bars", '<h2>Detections</h2><div class="bar all"><i></i><b>4,340</b><span>found by the waste prompts</span></div><div class="bar kept"><i></i><b>921</b><span>left after the look-alikes and the ground check</span></div>', m0, s["out"], z=10)
js.append(f'tl.fromTo("#{b}i .all i",{{scaleX:0}},{{scaleX:1,duration:1.4,ease:"power2.out"}},{m0 + .3:.3f});')
js.append(f'tl.fromTo("#{b}i .kept",{{opacity:0}},{{opacity:1,duration:.3}},{c[5] + .2:.3f});')
js.append(f'tl.fromTo("#{b}i .kept i",{{scaleX:{4340 / 921:.3f}}},{{scaleX:1,duration:1.6,ease:"power3.inOut"}},{c[5] + .2:.3f});')

# ---- 8 is it right ----
s = T["s8"]
c = s["cue"]
strip(s["in"])
grid = lambda k: "".join(f'<i class="{"y" if i < k else ""}"></i>' for i in range(100))
cells = lambda k, cls: "".join(f'<i class="{cls}"></i>' for _ in range(k))
sp = block("board", f'<h2>98 frames, labelled by hand</h2><div class="two"><div class="g1"><div class="grid n7">{cells(EV["n_tune"], "t")}</div><span>{EV["n_tune"]} to set the threshold</span></div>'
           f'<div class="g2"><div class="grid n7">{cells(EV["n_test"], "y")}</div><span>{EV["n_test"]} to test it,<br>from other neighbourhoods</span></div></div>', s["in"], c[2] - .05, z=10)
js.append(f'tl.fromTo("#{sp}i .grid i",{{opacity:0,scale:.4}},{{opacity:1,scale:1,duration:.25,stagger:.02}},{c[1]:.3f});')
js.append(f'tl.fromTo("#{sp}i .two span",{{opacity:0}},{{opacity:1,duration:.4,stagger:.5}},{c[1] + 1.8:.3f});')
bd = block("board", f'<h2>On the {EV["n_test"]} test frames</h2>'
           f'<div class="two"><div class="g1"><div class="grid">{grid(73)}</div><h3>73 %</h3><span>of flagged frames really show waste<br>95 % interval 56 to 89 %</span></div>'
           f'<div class="g2"><div class="grid">{grid(50)}</div><h3>About half</h3><span>of frames with waste are found<br>95 % interval 21 to 100 %</span></div></div>', c[2] - .05, c[4] - .1, z=10, enter="")
for g, at in (("g1", c[2]), ("g2", c[3])):
    js.append(f'tl.fromTo("#{bd}i .{g}",{{opacity:0,y:24}},{{opacity:1,y:0,duration:.4,ease:"power3.out"}},{at:.3f});')
    js.append(f'tl.fromTo("#{bd}i .{g} .y",{{backgroundColor:"#d9dedb"}},{{backgroundColor:"#f5b800",duration:.12,stagger:.012}},{at + .25:.3f});')
w0, wc = c[4] - .1, c[5] + .55
rd = M["wrong"]["ready"]
lead = wc - w0
video(V / "rec/wrong.mp4", w0, s["out"], M["wrong"]["click"] - lead, 1.0, zoom=[(w0, 1.35, 66, 40), (w0 + 2.2, 1.35, 66, 40), (w0 + 3.0, 1.35, 66, 64)])
sound("click", wc)

# ---- 9 privacy ----
s = T["s9"]
video(V / "clips/crowd_plain.mp4", s["in"], s["out"], 0, min(1, 5.4 / (s["out"] - s["in"])))

# ---- 10 next, close ----
s = T["s10"]
c = s["cue"]
strip(s["in"])
end = s["cues"][-1][1] + .5
video(V / "clips/gasan_plain.mp4", s["in"], end, 2.4, 4.5 / (end - s["in"]))
html.append(f'<div id="shade" class="clip layer" data-start="{s["in"]:.3f}" data-duration="{end - s["in"]:.3f}" data-track-index="1" style="z-index:3;background:rgba(28,47,46,.72)"></div>')
block("ask10", "<span>One crew, one month</span>", s["in"] + .8, c[1] - .1, z=12)
block("ask10", "<span>How many hours does waste<br>stay on the sidewalk?</span>", c[1], end, z=12)
b = block("title", f"<h1>DumpSpot</h1><p>From a walk to a worklist</p><div class='row'>{cuts}</div>", end, TOTAL, z=14, enter="")
js.append(f'tl.fromTo("#{b}i h1, #{b}i p",{{y:50,opacity:0}},{{y:0,opacity:1,duration:.5,stagger:.12,ease:"power4.out"}},{end + .1:.3f});')
js.append(f'tl.fromTo("#{b}i .row img",{{y:90,opacity:0}},{{y:0,opacity:1,duration:.5,stagger:.07,ease:"back.out(1.5)"}},{end + .4:.3f});')

# ---- captions ----
for k, v in T.items():
    for i, (a, e, txt) in enumerate(v["cues"]):
        words, chunks = txt.split(), []
        size = max(1, round(len(txt) / 62 + .35))
        step = len(txt) / size
        cur = ""
        for w_ in words:
            if cur and len(cur) + len(w_) / 2 > step and len(chunks) < size - 1:
                chunks.append(cur); cur = w_
            else:
                cur = f"{cur} {w_}".strip()
        chunks.append(cur)
        total, at = sum(map(len, chunks)), a
        for j, ch in enumerate(chunks):
            stop = at + (e - a) * len(ch) / total
            last = stop + .32 if j == len(chunks) - 1 else stop
            html.append(f'<div id="{uid("cap")}" class="clip cap" data-start="{at:.3f}" data-duration="{last - at - .02:.3f}" data-track-index="9" style="z-index:50"><span>{ch}</span></div>')
            at = stop

# ---- audio ----
music = V / "audio" / "score.wav"
subprocess.run([str(ROOT.parent / "Codegeist-StreetDesk/video/.venv/Scripts/python.exe"), str(V / "score.py"), str(TOTAL), str(music), "--marks", f'{T["s3"]["in"]:.2f},{T["s8"]["in"]:.2f},{T["s10"]["cue"][2]:.2f}'], check=True)
aud = [f'<audio id="nar_{k}" src="{media(V / "audio" / f"{k}.wav", "a")}" data-start="{v["say"]:.3f}" data-duration="{D[k]["duration"]:.3f}" data-track-index="20" data-volume="1"></audio>' for k, v in T.items()]
aud += [f'<audio id="sfx_{i}" src="assets/a/{f}" data-start="{a:.3f}" data-duration="{d:.3f}" data-track-index="21" data-volume="{.5 if f.startswith("click") else .3}"></audio>' for i, (a, d, f) in enumerate(SFX)]
aud.append(f'<audio id="music" src="{media(music, "a")}" data-start="0" data-duration="{TOTAL:.3f}" data-track-index="22" data-volume="0.15"></audio>')

shutil.copy(next(iter(NM.rglob("gsap.min.js"))), A / "gsap.min.js")
shutil.copy(ROOT / "web/vendor/overpass.woff2", A / "fonts" / "overpass.woff2")
css = """
@font-face{font-family:Overpass;src:url(assets/fonts/overpass.woff2) format("woff2");font-weight:100 900}
*{box-sizing:border-box;margin:0}
body{background:#1c2f2e}
#root{position:relative;width:1920px;height:1080px;overflow:hidden;background:#1c2f2e;font-family:Overpass,sans-serif;color:#1c2f2e}
.layer{position:absolute;inset:0;transform-origin:50% 50%}
.layer video,.layer img{position:absolute;left:0;top:0;width:1920px;height:1080px;object-fit:cover}
.place{position:absolute;left:96px;top:84px}
.place>div{background:#f5f8f6;border-left:14px solid #f5b800;padding:20px 32px 14px}
.place b{display:block;font-size:44px;font-weight:800;letter-spacing:-.02em;line-height:1.1}
.place span{font-size:32px;color:#51625f}
.cap{position:absolute;left:0;right:0;bottom:64px;text-align:center}
.cap span{display:inline-block;max-width:1500px;background:rgba(28,47,46,.9);color:#fff;font-size:40px;font-weight:600;line-height:1.25;padding:14px 30px 8px;border-radius:6px}
.title{position:absolute;inset:0;background:#f5f8f6}
.title>div{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:24px}
.title h1{font-size:190px;font-weight:900;letter-spacing:-.04em;line-height:1}
.title p{font-size:52px;color:#51625f}
.title .row{display:flex;align-items:flex-end;justify-content:center;gap:44px;margin-top:30px;padding:0 60px 26px;border-bottom:22px solid #f5b800}
.title .row img{height:150px;width:auto;max-width:210px;object-fit:contain}
.ask{position:absolute;left:96px}
.ask span{display:inline-block;background:#f5b800;font-size:46px;font-weight:700;padding:16px 28px 8px;border-radius:6px}
.board{position:absolute;inset:0;background:#f5f8f6}
.board>div{height:100%;padding:130px 150px}
.board h2{font-size:84px;font-weight:800;letter-spacing:-.03em;line-height:1.1}
.board p{font-size:38px;color:#51625f;margin-top:10px}
.bar{position:relative;margin-top:64px}
.bar i{display:block;height:104px;background:#b4bdb9;transform-origin:0 50%}
.bar.all i{width:1620px}.bar.kept i{width:344px;background:#f5b800}
.bar b{font-size:78px;font-weight:800;letter-spacing:-.03em;margin-right:22px;line-height:1.5}
.bar span{font-size:38px;color:#51625f}
.two{display:flex;gap:150px;margin-top:44px}
.grid{display:grid;grid-template-columns:repeat(20,27px);gap:8px}
.grid i{width:27px;height:27px;background:#d9dedb;border-radius:3px}
.grid.n7{grid-template-columns:repeat(10,52px);gap:12px}.grid.n7 i{width:52px;height:52px}.grid.n7 .t{background:#b4bdb9}.grid.n7 .y{background:#f5b800}.grid.n7+span{display:block;margin-top:26px;font-size:40px}
.pills{display:flex;flex-wrap:wrap;gap:24px 26px;margin-top:64px;max-width:1500px}.pills span{background:#d9dedb;font-size:48px;font-weight:600;padding:18px 32px 10px;border-radius:6px}
.two h3{font-size:104px;font-weight:800;letter-spacing:-.04em;line-height:1;margin-top:38px}
.two span{font-size:34px;color:#51625f;line-height:1.35}
.no{position:absolute;border:4px dashed #fff;box-shadow:0 0 0 2px #1c2f2e88}
.verdict{position:absolute;left:96px;top:84px}
.verdict>div{background:#1c2f2e;color:#fff;padding:22px 34px 14px;border-radius:6px}
.verdict b{display:block;font-size:54px;font-weight:800;letter-spacing:-.02em;line-height:1.1}
.verdict span{font-size:36px;color:#d9dedb}
.ask10{position:absolute;inset:0}
.ask10>div{height:100%;display:flex;align-items:center;justify-content:center;text-align:center;padding-bottom:90px}
.ask10 span{color:#fff;font-size:104px;font-weight:800;letter-spacing:-.03em;line-height:1.12}
.strip{position:absolute;inset:0;overflow:hidden}
.strip>div{width:100%;height:100%;background:#f5b800 radial-gradient(circle,#dba400 0 26px,transparent 27px) 0 0/108px 108px}
"""
page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>DumpSpot demo</title><script src="assets/gsap.min.js"></script><style>{css}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
{chr(10).join(html)}
{chr(10).join(aud)}
</div>
<script>
window.__timelines = window.__timelines || {{}};
const tl = gsap.timeline({{paused:true}});
{chr(10).join(js)}
window.__timelines["main"] = tl;
</script></body></html>"""
(HF / "index.html").write_text(page, encoding="utf-8")
print("total", TOTAL, {k: round(v["in"], 1) for k, v in T.items()})
