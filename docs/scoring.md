# Spot score and ranking

A transparent heuristic for deciding where to look first. It is not a standard and has not been calibrated against district records.

**Spot score, 0 to 100** (`dumpspot/hotspots.py`)

| Part | Points | Why |
|---|---|---|
| Waste pixels / sidewalk pixels in the clearest frame, full marks at 10 % | 45 | How much of the walking space is taken |
| Items seen at once, full marks at 6 | 30 | More items, more collection work |
| Pile (pile prompt fired, or 3+ bags or boxes together) | 25 | Piles attract more dumping and need a vehicle |

Furniture is not scored. The furniture prompt mostly found cafe chairs, stone blocks and planters, so it is switched off.

If hardly any sidewalk is visible, 5 % of the image is used as the divisor so the share cannot explode.

**Place ranking.** Cells are 50 m squares. A cell scores its worst sighting plus half the sum of the others. Photos carry their own GPS. Video positions are interpolated between the start of the walk and the photo taken right after it, so they are approximate. Walks with no end photo are left out of the grid.

**Words.** A tied district bag waiting for the evening collection is legal. The app therefore says "waste on the sidewalk", and adds "outside put-out hours" only where the district publishes those hours.
