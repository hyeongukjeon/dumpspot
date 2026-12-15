# DumpSpot

**DumpSpot turns an ordinary walk with a phone into a ranked worklist of waste left on sidewalks.**

Built for [Arbiter Hacks V1](https://arbiter-hacks-v1.devpost.com), Theme Track: Rethinking Waste.

**Try it: https://hyeongukjeon.github.io/dumpspot/**

![The worklist and map, with one place open](docs/img/worklist.png)

## The problem

In Seoul, household waste goes out in front of your own door, in the evening. Each district publishes its hours: from 18:00 in Geumcheon-gu, from 20:00 in Guro-gu. What sits on the sidewalk in the middle of the day is outside those hours. It takes up walking space, and bags and boxes that could be recycled lie in the same heap.

A crew can only clear what it knows about. DumpSpot gives it a list: what is there, where, when it was seen, how bad it is, and what the district's own rule says.

## What it does

- **Worklist and map.** Every marker is the actual waste, cut out of the street photo. The worst places come first.
- **Why a place ranks where it does.** Share of the sidewalk covered, number of items, and whether it is a pile. The formula is in [docs/scoring.md](docs/scoring.md).
- **The district's rule next to the photo.** Put-out hours for nine districts and sorting rules by item, each with a link to the official page.
- **Weekly brief.** The ten places to clear first, to print or download as CSV.
- **A person decides.** "Collected" and "Not waste" update the list. They are stored in your browser only.

## How it works

```
walk video + photos ─► frames every 2.5 s ─► SAM 3, text prompts ─► filters ─► sightings ─► scores ─► blur ─► web app
```

1. **Frames with positions.** Photos have GPS. Video positions are estimated between the start of the walk and the photo taken right after it. If there was no such photo, only the start point is used and the place is marked as rough.
2. **SAM 3, no training.** Each frame is encoded once and asked 21 text prompts: "garbage bag", "discarded cardboard box", "litter on the ground", and also things that only look like waste, such as "bench", "sandbag" and "electrical cabinet". When a look-alike fits the same pixels better, the waste label is dropped. Frames with possible waste get five more prompts, such as "traffic cone" and "truck".
3. **Filters for what is not left on the street.** Bags someone is carrying, things inside a bin, boxes on shop shelves, scooters and trucks, and sandbags holding down cones and signs. They cut 4,340 raw waste detections to 921.
4. **Sightings.** The same bag shows up in many frames. Detections close in time and place become one sighting, shown by its clearest frame.
5. **Privacy.** A separate SAM 3 pass blurs heads, faces and number plates before any image is exported. The published frames were then checked by eye.

## How often it is right

98 frames were labelled by hand without seeing the model's output. Whole neighbourhoods were assigned either to tuning or to testing. The confidence threshold was chosen on the first group, and these numbers come only from the second (49 frames).

| Measure | Result | 95 % interval |
|---|---|---|
| Flagged frames that really show waste | 73 % | 56 to 89 % |
| Frames with waste that were flagged | about 50 % | 21 to 100 % |
| Bags, boxes and other large items found | 10 of 15 | |
| Small litter found | 10 of 14 | |

The sample is small, so the intervals are wide. One person did all the labelling, and some scenes are hard to call, such as boxes outside a shop. The filter rules were written earlier while looking at unlabelled detections from all neighbourhoods, so only the threshold is fully held out. Details: [docs/evaluation.md](docs/evaluation.md).

## What it cannot tell you

- Who left the waste, or whether a fine applies. A tied district bag is legal during put-out hours, and some bags may be the cleaning crew's own.
- Exact positions from video.
- Whether the waste is still there. Each place was seen once, at the time shown, so this is a list of what was found, not proof that a place is always dirty.
- The mistakes are left in the demo on purpose. A scooter's hand covers and a round beer sign are in there as "waste".

## Data in this version

153 minutes of video and 568 photos from 12 neighbourhoods of Seoul, recorded by Hyeonguk Jeon on foot in October and November 2026, before the hackathon. That gives 4,211 frames and 199 sightings. The 80 highest-scoring ones are in the app, 74 of them outside put-out hours. A few frames that showed the front doors of homes or were otherwise private were left out. The original videos and photos are not in this repository.

## Run it

**The web app** needs no build step and no keys:

```
python -m http.server 5301 --directory web
```

Then open http://localhost:5301.

**The pipeline on your own walks** needs Python 3.12, ffmpeg and an NVIDIA GPU. It was built on an RTX 4070 Laptop with 8 GB, at about 1.1 seconds per frame. SAM 3 weights are gated: request access on [Hugging Face](https://huggingface.co/facebook/sam3) and log in first.

```
python -m venv .venv
.venv\Scripts\activate
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt
copy .env.example .env          # set the folder that holds your walks

python -m dumpspot.manifest     # list photos and videos
python -m dumpspot.frames       # frames with positions
python -m dumpspot.segment      # SAM 3, resumes if interrupted
python -m dumpspot.segment --extra
python -m dumpspot.items        # filters
python -m dumpspot.hotspots --thr 0.3
python -m dumpspot.publish      # blur and export for the web app
```

`dumpspot/manifest.py` expects the folder layout and shooting logs of these walks, so adapt that step to your own files. To measure accuracy on your data, run `dumpspot.sample`, label at `python tools/label_server.py`, then run `dumpspot.evaluate`.

## Next

- Walk the same route twice a week. Only repeat visits can show which places keep filling up.
- Ask a district cleaning team to use the list for a month, and measure how long waste stays on the sidewalk.
- Tell shop stock from waste, the most common hard case in the labels.

## Credits

Code was written with Claude Code. Hyeonguk Jeon recorded all the street videos and photos, chose SAM 3 for the detection, and labelled the validation set.

MIT licence for the code. Third-party material and licences: [THIRD_PARTY.md](THIRD_PARTY.md).
