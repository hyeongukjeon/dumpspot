from __future__ import annotations

import math
import os
import re
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATA, OUT = ROOT / "data", ROOT / "outputs"
SITEDATA = Path(os.environ.get("DUMPSPOT_SITEDATA", ""))

LONG_SIDE = 1280      # px, long side of every analysed image
STEP_S = 2.5          # one video frame per 2.5 s, about 3 m of walking
END_PHOTO_S = 90      # a photo this soon after a video ends marks where the walk stopped
SPEED = (0.5, 2.0)    # m/s; straight-line speeds outside this mean the walk turned back or the match is wrong

AREAS = {
    "L04": "Gasan", "L11": "Gasan", "L27": "Gasan", "L18": "Gasan", "L22": "Gasan", "L25": "Gasan",
    "E14": "Gasan", "REF": "Gasan", "L19": "Mokdong", "L32": "Mokdong", "E17": "Sangam", "E03": "Sangam",
    "E02": "Sangam", "P04": "Sangam", "L29": "Sangam", "L05": "Sangam", "L06": "Seocho", "L07": "Seocho",
    "L21": "Yangjae", "L01": "Yongsan", "L15": "Guro", "L02": "Yangpyeong", "E25": "Yeouido",
    "E21": "Boramae", "E12": "Sangil", "E28": "Hwagok",
}


def walk_code(folder: str) -> str:
    """Folder names carry a site code in brackets; the rest of the name is not used or published."""
    m = re.search(r"\(([A-Z]\d{2})\)", folder)
    return m.group(1) if m else "REF"


def metres(lat1, lon1, lat2, lon2) -> float:
    k = math.cos(math.radians((lat1 + lat2) / 2))
    return 111_320 * math.hypot(lat2 - lat1, (lon2 - lon1) * k)
