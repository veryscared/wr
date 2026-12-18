import csv
import html
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request

CSV_PATH = "_data/wr.csv"
TITLES_CACHE_PATH = "_data/titles.json"
QUALITY_CACHE_PATH = "_data/quality.json"

BAD_TITLES = {"", "-", "- youtube", "youtube", "before you continue to youtube"}


def clean_title(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(str(raw)).strip()
    if text.endswith(" - YouTube"):
        text = text[: -len(" - YouTube")].strip()
    if text.lower() in BAD_TITLES:
        return ""
    return text


def extract_yt_id(url: str) -> str | None:
    if not url:
        return None
    m = re.search(r"(?:v=|youtu\.be/|/embed/|/shorts/)([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else None


def parse_timestamp_seconds(raw_ts: str | None) -> int | None:
    if not raw_ts:
        return None
    s = raw_ts.strip().lower()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    m = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?", s)
    if m and any(m.groups()):
        hours = int(m.group(1) or 0)
        minutes = int(m.group(2) or 0)
        seconds = int(m.group(3) or 0)
        return hours * 3600 + minutes * 60 + seconds
    return None


def extract_timestamp_suffix(url: str) -> str:
    if not url:
        return ""
    parsed = urllib.parse.urlparse(url.strip())
    query_params = urllib.parse.parse_qs(parsed.query)

    ts_raw = None
    for key in ("t", "start"):
        if key in query_params and query_params[key]:
            ts_raw = query_params[key][0]
            break

    if not ts_raw and parsed.fragment:
        frag_params = urllib.parse.parse_qs(parsed.fragment)
        if "t" in frag_params and frag_params["t"]:
            ts_raw = frag_params["t"][0]

    if not ts_raw:
        m = re.search(r"[?&#](?:t|start)=([0-9hms]+)", url, re.IGNORECASE)
        if m:
            ts_raw = m.group(1)

    secs = parse_timestamp_seconds(ts_raw)
    return f"-{secs}" if secs is not None and secs >= 0 else ""


def build_base_slug(url: str, fallback_index: int) -> str:
    yt_id = extract_yt_id(url)
    if yt_id:
        return f"{yt_id}{extract_timestamp_suffix(url)}"
    return f"item-{fallback_index}"


def fetch_title_oembed(yt_id: str) -> str:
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
            return clean_title(data.get("title"))
    except Exception:
        return ""


def fetch_title_innertube(yt_id: str) -> str:
    endpoint = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false"
    clients = [
        (
            {
                "clientName": "ANDROID",
                "clientVersion": "19.09.37",
                "androidSdkVersion": 34,
                "hl": "en",
                "gl": "US",
            },
            "com.google.android.youtube/19.09.37 (Linux; U; Android 14) gzip",
        ),
        (
            {
                "clientName": "WEB",
                "clientVersion": "2.20260101.00.00",
                "hl": "en",
                "gl": "US",
            },
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        ),
    ]

    for context_client, ua in clients:
        payload = json.dumps(
            {
                "videoId": yt_id,
                "context": {"client": context_client},
            }
        ).encode("utf-8")
        try:
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "User-Agent": ua,
                    "X-Goog-Api-Format-Version": "2",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            title = clean_title((data.get("videoDetails") or {}).get("title"))
            if title:
                return title
        except Exception:
            continue
    return ""


def fetch_title_watch_page(yt_id: str) -> str:
    watch_url = f"https://www.youtube.com/watch?v={yt_id}"
    try:
        req = urllib.request.Request(
            watch_url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            page_html = resp.read().decode("utf-8", errors="ignore")

        m_player = re.search(
            r"ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;\s*(?:var|const|let|<\/script>)",
            page_html,
            re.DOTALL,
        )
        if m_player:
            try:
                player_json = json.loads(m_player.group(1))
                title = clean_title(
                    (player_json.get("videoDetails") or {}).get("title")
                )
                if title:
                    return title
            except Exception:
                pass

        for pattern in [
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\'](.*?)["\']',
            r'<meta[^>]+name=["\']title["\'][^>]+content=["\'](.*?)["\']',
        ]:
            m_meta = re.search(pattern, page_html, re.IGNORECASE | re.DOTALL)
            if m_meta:
                title = clean_title(m_meta.group(1))
                if title:
                    return title

        m_title = re.search(
            r"<title[^>]*>(.*?)</title>", page_html, re.IGNORECASE | re.DOTALL
        )
        if m_title:
            return clean_title(m_title.group(1))
    except Exception:
        pass
    return ""


def fetch_title(yt_id: str) -> str:
    for fn in (fetch_title_oembed, fetch_title_innertube, fetch_title_watch_page):
        title = fn(yt_id)
        if title:
            return title
    return ""


def format_quality_label(height: int | None) -> str:
    if not height or height <= 0:
        return ""
    if height >= 2160:
        return f"4K ({height}p)"
    return f"{height}p"


def fetch_quality_ytdlp(yt_id: str) -> str:
    url = f"https://www.youtube.com/watch?v={yt_id}"
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--dump-single-json", "--no-warnings", url],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0 or not proc.stdout:
            return ""
        info = json.loads(proc.stdout)
        heights = []
        for fmt in info.get("formats") or []:
            vcodec = fmt.get("vcodec")
            h = fmt.get("height")
            if vcodec and vcodec != "none" and isinstance(h, (int, float)) and h > 0:
                heights.append(int(h))
        if heights:
            return format_quality_label(max(heights))
        h_top = info.get("height")
        if isinstance(h_top, (int, float)) and h_top > 0:
            return format_quality_label(int(h_top))
    except Exception:
        return ""
    return ""


def load_optional_json(path: str) -> dict:
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                return data
    return {}


def main():
    title_map: dict[str, str] = {}
    for k, v in load_optional_json(TITLES_CACHE_PATH).items():
        cleaned = clean_title(v if isinstance(v, str) else "")
        if cleaned:
            title_map[k] = cleaned

    quality_map: dict[str, str] = {}
    for k, v in load_optional_json(QUALITY_CACHE_PATH).items():
        if isinstance(v, str) and v.strip():
            quality_map[k] = v.strip()

    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = list(reader.fieldnames or [])
        for col in ("slug", "Video Title", "Quality"):
            if col not in fieldnames:
                fieldnames.append(col)
        rows = list(reader)

    for row in rows:
        yt_id = extract_yt_id(row.get("Video", ""))
        if not yt_id:
            continue
        existing_t = clean_title(row.get("Video Title"))
        if existing_t and yt_id not in title_map:
            title_map[yt_id] = existing_t
        existing_q = (row.get("Quality") or "").strip()
        if existing_q and yt_id not in quality_map:
            quality_map[yt_id] = existing_q

    unique_ids: list[str] = []
    seen: set[str] = set()
    for row in rows:
        yt_id = extract_yt_id(row.get("Video", ""))
        if yt_id and yt_id not in seen:
            seen.add(yt_id)
            unique_ids.append(yt_id)

    missing_titles = [yt_id for yt_id in unique_ids if not title_map.get(yt_id)]
    missing_qualities = [yt_id for yt_id in unique_ids if not quality_map.get(yt_id)]
    print(
        f"Unique videos: {len(unique_ids)} | "
        f"Missing titles: {len(missing_titles)} | "
        f"Missing qualities: {len(missing_qualities)}"
    )

    for idx, yt_id in enumerate(missing_titles, 1):
        t = fetch_title(yt_id)
        if t:
            title_map[yt_id] = t
        print(f"[Title {idx}/{len(missing_titles)}] {yt_id} -> {t or 'unavailable'}")
        if idx < len(missing_titles):
            time.sleep(random.uniform(0.3, 0.7))

    for idx, yt_id in enumerate(missing_qualities, 1):
        q = fetch_quality_ytdlp(yt_id)
        if q:
            quality_map[yt_id] = q
        print(f"[Quality {idx}/{len(missing_qualities)}] {yt_id} -> {q or 'unavailable'}")
        if idx < len(missing_qualities):
            time.sleep(random.uniform(0.3, 0.7))

    # Preserve existing slugs; generate deterministic YouTube ID (+ timestamp) slugs for blank ones
    used_slugs: set[str] = set()
    for row in rows:
        existing_slug = (row.get("slug") or "").strip()
        if existing_slug:
            used_slugs.add(existing_slug)

    for idx, row in enumerate(rows, 1):
        existing_slug = (row.get("slug") or "").strip()
        if existing_slug:
            row["slug"] = existing_slug
        else:
            base = build_base_slug(row.get("Video", ""), idx)
            candidate = base
            counter = 2
            while candidate in used_slugs:
                candidate = f"{base}-{counter}"
                counter += 1
            row["slug"] = candidate
            used_slugs.add(candidate)

        yt_id = extract_yt_id(row.get("Video", ""))
        current_t = clean_title(row.get("Video Title"))
        current_q = (row.get("Quality") or "").strip()

        if not current_t and yt_id and title_map.get(yt_id):
            row["Video Title"] = title_map[yt_id]
        elif current_t:
            row["Video Title"] = current_t
        else:
            row["Video Title"] = ""

        if not current_q and yt_id and quality_map.get(yt_id):
            row["Quality"] = quality_map[yt_id]
        else:
            row["Quality"] = current_q

    with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Updated {CSV_PATH} with {len(rows)} rows.")


if __name__ == "__main__":
    main()
