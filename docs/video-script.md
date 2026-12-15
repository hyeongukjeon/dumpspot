# Demo video

Built from real footage and recordings of the running app. Nothing on screen is a mock-up.

| File | What it does |
|---|---|
| `video/clip.py` | Street footage: blurs faces and plates, outlines the waste with the app's own prompts and filters |
| `video/stills.py` | Blurred stills for the "what is not waste" part |
| `video/record.mjs` | Records the app while it is being used |
| `video/narration.json`, `video/voice.py` | Narration, spoken by Kokoro-82M on the laptop |
| `video/score.py` | Background music, synthesised from scratch |
| `video/film.py` | Puts everything on one timeline for HyperFrames |

## Narration

**Street, Mokdong.** Monday, twenty past one in the afternoon. Mokdong, Seoul. This district lets people put their trash out after sunset. This pile is already here.

**Street, Seocho and Gasan.** So are these boxes. And these bags, next to the bins. Anyone walking past can see them. But the crew that could clear them needs a list.

**Name and worklist.** This is DumpSpot. You record a walk on your phone, and it turns the video into that list. Worst places first.

**Map and one place.** Every marker on the map is the real waste, cut out of the street photo. Open one, and you see what was found, and when. Here, that was outside the district's put-out hours, with a link to the official page. Below that, why it ranks here, and how each item should have been sorted.

**Weekly brief.** The weekly brief is for the crew. Ten places to clear first, ready to print, or to download as a spreadsheet.

**SAM 3 in words.** Under the hood, we use SAM three, with no training. We just ask it in words. Garbage bag. Cardboard box. Litter on the ground.

**What is not waste.** The harder question is what isn't waste. A shopping bag in someone's hand. A delivery box on a scooter. A sandbag holding down a traffic cone. So we ask about the look-alikes too, and check what each thing is resting on. That cuts more than four thousand detections down to about nine hundred.

**Accuracy and a mistake.** Is it right? We labelled ninety-eight frames by hand, and tested on neighbourhoods we hadn't used for tuning. When DumpSpot flags a frame, it's right seventy-three percent of the time. It finds about half of the frames with waste. It's a small test, and we left the mistakes in. One tap removes them.

**Privacy.** Faces and number plates are blurred before any image leaves the laptop.

**What comes next.** Next, we want to give this list to one cleaning crew for a month, and measure one thing. How many hours does waste stay on the sidewalk? That's the number DumpSpot is here to bring down.

