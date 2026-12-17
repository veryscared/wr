import csv
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request

CSV_PATH = "_data/wr.csv"
TITLES_PATH = "_data/titles.json"


def extract_yt_id(url: str) -> str | None:
    if not url:
        return None
    m = re.search(r"(?:v=|youtu\.be/|/embed/|/shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def fetch_title(yt_id: str) -> str:
    watch_url = f"https://www.youtube.com/watch?v={yt_id}"
    oembed_url = (
        "https://www.youtube.com/oembed?url="
        + urllib.parse.quote(watch_url, safe="")
        + "&format=json"
    )
    try:
        req = urllib.request.Request(oembed_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return (data.get("title") or "").strip()
    except Exception:
        return ""


def main():
    os.makedirs("_data", exist_ok=True)
    titles = {}
    if os.path.exists(TITLES_PATH):
        with open(TITLES_PATH, "r", encoding="utf-8") as f:
            titles = json.load(f)

    unique_ids = []
    seen = set()
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            yt_id = extract_yt_id(row.get("Video", ""))
            if yt_id and yt_id not in seen:
                seen.add(yt_id)
                unique_ids.append(yt_id)

    missing = [yt_id for yt_id in unique_ids if not titles.get(yt_id)]
    print(f"Unique videos: {len(unique_ids)} | Missing titles: {len(missing)}")

    for idx, yt_id in enumerate(missing, 1):
        title = fetch_title(yt_id)
        titles[yt_id] = title
        print(f"[{idx}/{len(missing)}] {yt_id} -> {title or 'unavailable'}")
        with open(TITLES_PATH, "w", encoding="utf-8") as f:
            json.dump(titles, f, indent=2, sort_keys=True)
        if idx < len(missing):
            time.sleep(random.uniform(0.5, 1.2))


if __name__ == "__main__":
    main()
