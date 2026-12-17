import csv
import html
import json
import os
import random
import re
import time
import urllib.parse
import urllib.request

CSV_PATH = "_data/wr.csv"
TITLES_PATH = "_data/titles.json"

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

        # 1. Check ytInitialPlayerResponse videoDetails.title if present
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

        # 2. Check <meta property="og:title"> or <meta name="title">
        for pattern in [
            r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\'](.*?)["\']',
            r'<meta[^>]+name=["\']title["\'][^>]+content=["\'](.*?)["\']',
        ]:
            m_meta = re.search(pattern, page_html, re.IGNORECASE | re.DOTALL)
            if m_meta:
                title = clean_title(m_meta.group(1))
                if title:
                    return title

        # 3. Fallback to <title> tag
        m_title = re.search(
            r"<title[^>]*>(.*?)</title>", page_html, re.IGNORECASE | re.DOTALL
        )
        if m_title:
            return clean_title(m_title.group(1))
    except Exception:
        pass
    return ""


def fetch_titles_data_api(yt_ids: list[str], api_key: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for i in range(0, len(yt_ids), 50):
        batch = yt_ids[i : i + 50]
        params = urllib.parse.urlencode(
            {
                "part": "snippet",
                "id": ",".join(batch),
                "key": api_key,
            }
        )
        url = f"https://www.googleapis.com/youtube/v3/videos?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            for item in data.get("items") or []:
                vid = item.get("id")
                title = clean_title(((item.get("snippet") or {}).get("title")))
                if vid and title:
                    found[vid] = title
        except Exception:
            continue
    return found


def fetch_title(yt_id: str) -> str:
    for fn in (fetch_title_oembed, fetch_title_innertube, fetch_title_watch_page):
        title = fn(yt_id)
        if title:
            return title
    return ""


def main():
    os.makedirs("_data", exist_ok=True)
    titles: dict[str, str] = {}
    if os.path.exists(TITLES_PATH):
        with open(TITLES_PATH, "r", encoding="utf-8") as f:
            titles = json.load(f)

    updated = False
    for k, v in list(titles.items()):
        if isinstance(v, str) and not clean_title(v):
            if v != "":
                titles[k] = ""
                updated = True

    unique_ids: list[str] = []
    seen: set[str] = set()
    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            yt_id = extract_yt_id(row.get("Video", ""))
            if yt_id and yt_id not in seen:
                seen.add(yt_id)
                unique_ids.append(yt_id)

    missing = [yt_id for yt_id in unique_ids if not clean_title(titles.get(yt_id))]
    print(f"Unique videos: {len(unique_ids)} | Missing titles: {len(missing)}")

    api_key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if missing and api_key:
        api_results = fetch_titles_data_api(missing, api_key)
        for yt_id, title in api_results.items():
            titles[yt_id] = title
            updated = True
            print(f"[API] {yt_id} -> {title}")
        missing = [yt_id for yt_id in missing if not clean_title(titles.get(yt_id))]

    for idx, yt_id in enumerate(missing, 1):
        title = fetch_title(yt_id)
        if title:
            titles[yt_id] = title
            updated = True
            print(f"[{idx}/{len(missing)}] {yt_id} -> {title}")
        else:
            titles.setdefault(yt_id, "")
            print(f"[{idx}/{len(missing)}] {yt_id} -> unavailable")
        if idx < len(missing):
            time.sleep(random.uniform(0.6, 1.4))

    if updated:
        with open(TITLES_PATH, "w", encoding="utf-8") as f:
            json.dump(titles, f, indent=2, sort_keys=True)


if __name__ == "__main__":
    main()
