"""Which AI models suit this computer: its memory, chip, graphics card and free disk space, and published scores."""

import re
import shutil
import subprocess
import sys
from functools import lru_cache
from typing import Any

# BRIDGE Medical Leaderboard, read on 2026-12-27: average without and with examples in the question, thinking off where that was
# measured. It tested the full-size models on clinical texts. A model that is not here has no published score and gets no place.
SOURCE = "https://huggingface.co/spaces/YLab-Open/BRIDGE-Medical-Leaderboard"
SCORES = {
    "gemma4:e4b": (39.19, 48.79), "gemma4:26b-a4b-it-qat": (44.51, 53.22), "gemma4:31b-it-qat": (46.74, 54.88),
    "qwen3.8:27b": (44.60, 55.67), "medgemma2:26b": (43.46, 51.48), "medgemma:27b": (40.80, 51.97),
    "qwen3:14b": (36.80, 46.64), "qwen3:30b-instruct": (36.87, 48.62), "llama3.1:8b": (28.98, 43.54), "gpt-oss:20b": (29.05, 25.14),
}
# The part of the model that is read for each word. The others read all of it
ACTIVE = {
    "gemma4:26b-a4b-it-qat": 4 / 26, "medgemma2:26b": 4 / 26, "qwen3:30b-instruct": 3 / 30, "qwen3.6:35b-a3b": 3 / 35, "qwen4:35b-a3b": 3 / 35,
    "inkling-2-mini:26b-a5b": 5.4 / 26, "gpt-oss:20b": 3.6 / 21,
}
# GB that the memory of an Apple chip delivers in a second. The smaller number where a chip exists in two versions
APPLE = {
    "M1": 68, "M1 Pro": 200, "M1 Max": 400, "M1 Ultra": 800, "M2": 100, "M2 Pro": 200, "M2 Max": 400, "M2 Ultra": 800,
    "M3": 100, "M3 Pro": 150, "M3 Max": 300, "M3 Ultra": 800, "M4": 120, "M4 Pro": 273, "M4 Max": 410,
}
NEWER = {"Pro": 200, "Max": 300, "Ultra": 800}  # a chip that is not in the list gets a careful guess
OTHER_APPLE, NO_CARD, CARD = 100, 50, 300
LOSES = {"fast": 0, "medium": 1, "slow": 3, "very slow": 12}  # points, because an answer that takes minutes is worth less


def _ask(*command: str) -> str:
    try:
        hidden = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no black window on Windows
        return subprocess.run(command, capture_output=True, text=True, timeout=5, creationflags=hidden).stdout.strip()
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


@lru_cache(maxsize=1)
def device() -> dict[str, Any]:
    """The chip, and the memory of an NVIDIA card in GB. Other cards are not recognised."""
    if sys.platform == "darwin":
        name = _ask("/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string")
        return {"chip": name.removeprefix("Apple ") if name.startswith("Apple ") else "", "card": "", "card_gb": 0.0}
    program = shutil.which("nvidia-smi")
    lines = _ask(program, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits").splitlines() if program else []
    cards = [(float(m[2]) / 1024, m[1].strip()) for line in lines if (m := re.fullmatch(r"(.+),\s*(\d+)", line.strip()))]
    size, name = max(cards, default=(0.0, ""))
    return {"chip": "", "card": name, "card_gb": round(size, 1)}


def speed(model: dict[str, Any], found: dict[str, Any]) -> str:
    """An estimate: for each word, the active part of the model is read from memory once. In practice about 70% of the full speed is reached."""
    size = float(model["bytes"]) / 1e9
    if found["chip"]:
        delivers = APPLE.get(found["chip"]) or NEWER.get(found["chip"].split()[-1], OTHER_APPLE)
    else:
        delivers = CARD if found["card_gb"] >= size + 1.5 else NO_CARD  # the text needs some room too
    helped = bool(found["chip"]) or delivers == CARD
    words = 0.7 * delivers / (size * ACTIVE.get(str(model["id"]), 1))
    if not helped:  # a processor alone needs minutes to read a paper, however quickly it writes
        return "slow" if words >= 4 else "very slow"
    return "fast" if words >= 20 else "medium" if words >= 8 else "slow" if words >= 4 else "very slow"


def rank(models: list[dict[str, Any]], memory: int | None, free: int, installed: list[str], found: dict[str, Any]) -> list[dict[str, Any]]:
    """Best first. Then the models without a published score, then those that this computer cannot run."""
    rows = []
    for model in models:
        score, pace = SCORES.get(model["id"]), speed(model, found)
        problem = "memory" if memory and model["memory"] > memory else "disk" if model["id"] not in installed and model["bytes"] > free else None
        points = sum(score) / 2 - LOSES[pace] if score else 0.0
        rows.append(model | {"score": score, "speed": pace, "problem": problem, "points": points, "group": "no" if problem else "ranked" if score else "unranked"})
    rows.sort(key=lambda r: (("ranked", "unranked", "no").index(r["group"]), -r["points"], r["memory"], r["bytes"]))
    for place, row in enumerate(rows, 1):
        del row["points"]
        row["rank"] = place if row["group"] == "ranked" else None
    return rows


def suggested(rows: list[dict[str, Any]], small: str) -> str:
    """The first of the ranking, if this computer answers with it in good time. Otherwise the small model that works everywhere."""
    best = rows[0]
    return str(best["id"]) if best["rank"] == 1 and best["speed"] in ("fast", "medium") else small
