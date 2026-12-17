import csv
import json
import os
import random
import re
import subprocess
import time

CSV_PATH = "_data/wr.csv"
JSON_PATH = "_data/quality.json"


def extract_yt_id(url: str) -> str | None:
    if not url:
        return None
    m = re.search(r"(?:v=|youtu\.be/|/embed/|/shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def format_resolution(height: int | None) -> str:
    if not height:
        return ""
    if height >= 2160:
        return "4K (2160p)"
    return f"{height}p"


def get_video_resolution(yt_id: str) -> str:
    url = f"https://www.youtube.com/watch?v={yt_id}"
    cmd = ["yt-dlp", "-j", "--no-warnings", "--skip-download", url]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not res.stdout.strip():
        return ""
    data = json.loads(res.stdout.splitlines()[0])
    heights = [
        f.get("height")
        for f in data.get("formats", [])
        if f.get("vcodec") not in (None, "none") and isinstance(f.get("height"), int)
    ]
    max_height = max(heights) if heights else data.get("height")
    return format_resolution(max_height)


def main():
    os.makedirs("_data", exist_ok=True)
    cache = {}
    if os.path.exists(JSON_PATH):
        with open(JSON_PATH, "r", encoding="utf-8") as f:
            cache = json.load(f)

    unique_ids = []
    seen = set()
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            yt_id = extract_yt_id(row.get("Video", ""))
            if yt_id and yt_id not in seen:
                seen.add(yt_id)
                unique_ids.append(yt_id)

    missing = [yt_id for yt_id in unique_ids if not cache.get(yt_id)]
    print(f"Unique videos: {len(unique_ids)} | Missing quality: {len(missing)}")

    for idx, yt_id in enumerate(missing, 1):
        res = get_video_resolution(yt_id)
        cache[yt_id] = res
        print(f"[{idx}/{len(missing)}] {yt_id} -> {res or 'unavailable'}")
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(cache, f, indent=2, sort_keys=True)
        if idx < len(missing):
            time.sleep(random.uniform(1.5, 3.0))


if __name__ == "__main__":
    main()
