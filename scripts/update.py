#!/usr/bin/env python3
"""Refresh official YG NEXT MONSTER YouTube channel statistics."""
import json
import os
import sys
import tempfile
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.json")
OUTPUT = os.path.join(ROOT, "docs", "stats.json")
HISTORY = os.path.join(ROOT, "data", "view_history.json")
API = "https://www.googleapis.com/youtube/v3"


def fail(message):
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(1)


def api_get(resource, params, api_key):
    query = urllib.parse.urlencode({**params, "key": api_key})
    request = urllib.request.Request(
        f"{API}/{resource}?{query}",
        headers={"User-Agent": "yg-next-monster-tracker/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
    except Exception as exc:
        fail(f"YouTube Data API ({resource}) falló: {exc}")
    if data.get("error"):
        fail(f"YouTube Data API: {data['error'].get('message', 'error desconocido')}")
    return data


def fetch_upload_ids(channel_id, api_key):
    # A channel's uploads playlist is its UC channel ID with the first two letters replaced.
    uploads_id = "UU" + channel_id[2:]
    video_ids = []
    page_token = None
    pages = 0
    while True:
        params = {"part": "contentDetails", "playlistId": uploads_id, "maxResults": 50}
        if page_token:
            params["pageToken"] = page_token
        data = api_get("playlistItems", params, api_key)
        for item in data.get("items", []):
            video_id = item.get("contentDetails", {}).get("videoId")
            if video_id and video_id not in video_ids:
                video_ids.append(video_id)
        page_token = data.get("nextPageToken")
        pages += 1
        if not page_token:
            break
        if pages >= 100:
            fail("El canal supera el límite de seguridad de 100 páginas de vídeos.")
    if not video_ids:
        fail("No se encontraron vídeos públicos en la lista oficial de subidas.")
    return video_ids


def fetch_channel(channel_id, api_key):
    data = api_get("channels", {
        "part": "snippet,statistics",
        "id": channel_id,
    }, api_key)
    items = data.get("items", [])
    if not items:
        fail("YouTube no devolvió el canal configurado.")
    channel = items[0]
    stats = channel.get("statistics", {})
    return {
        "id": channel["id"],
        "title": channel.get("snippet", {}).get("title", "YG NEXT MONSTER"),
        "subscribers": int(stats["subscriberCount"]) if stats.get("subscriberCount") else None,
        "total_views": int(stats.get("viewCount", 0)),
        "video_count": int(stats.get("videoCount", 0)),
        "hidden_subscribers": bool(stats.get("hiddenSubscriberCount", False)),
    }


def fetch_videos(video_ids, api_key):
    found = {}
    for start in range(0, len(video_ids), 50):
        batch = video_ids[start:start + 50]
        data = api_get("videos", {
            "part": "snippet,statistics",
            "id": ",".join(batch),
        }, api_key)
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            statistics = item.get("statistics", {})
            if "viewCount" not in statistics:
                continue
            thumbnails = snippet.get("thumbnails", {})
            thumbnail = (
                thumbnails.get("high")
                or thumbnails.get("medium")
                or thumbnails.get("default")
                or {}
            )
            found[item["id"]] = {
                "id": item["id"],
                "title": snippet.get("title", "Vídeo de YG NEXT MONSTER"),
                "published_at": snippet.get("publishedAt"),
                "views": int(statistics["viewCount"]),
                "thumbnail": thumbnail.get("url"),
                "url": f"https://www.youtube.com/watch?v={item['id']}",
            }
    missing = [video_id for video_id in video_ids if video_id not in found]
    if missing:
        fail("YouTube no devolvió estadísticas para: " + ", ".join(missing[:10]))
    return list(found.values())


def load_history():
    if not os.path.exists(HISTORY):
        return {"snapshots": []}
    try:
        with open(HISTORY, encoding="utf-8") as stream:
            data = json.load(stream)
        if not isinstance(data.get("snapshots"), list):
            raise ValueError("snapshots debe ser una lista")
        return data
    except Exception as exc:
        fail(f"No se pudo leer el historial: {exc}")


def update_history(history, videos, subscribers, now):
    snapshot = {
        "captured_at": now.isoformat().replace("+00:00", "Z"),
        "subscribers": subscribers,
        "views": {video["id"]: video["views"] for video in videos},
    }
    snapshots = history.setdefault("snapshots", [])
    if snapshots:
        previous = datetime.fromisoformat(snapshots[-1]["captured_at"].replace("Z", "+00:00"))
        if (now - previous).total_seconds() < 300:
            snapshots[-1] = snapshot
        else:
            snapshots.append(snapshot)
    else:
        snapshots.append(snapshot)
    cutoff = now.timestamp() - 26 * 60 * 60
    history["snapshots"] = [
        item for item in snapshots
        if datetime.fromisoformat(item["captured_at"].replace("Z", "+00:00")).timestamp() >= cutoff
    ]
    return history


def nearest_snapshot(history, now, minimum_minutes, maximum_minutes, target_minutes):
    candidates = []
    for snapshot in history.get("snapshots", []):
        captured = datetime.fromisoformat(snapshot["captured_at"].replace("Z", "+00:00"))
        age = (now - captured).total_seconds() / 60
        if minimum_minutes <= age <= maximum_minutes:
            candidates.append((abs(age - target_minutes), captured, snapshot))
    best = min(candidates, key=lambda item: item[0]) if candidates else None
    return (best[1], best[2]) if best else (None, None)


def growth_since(history, now, current_views, current_subscribers, minimum_minutes, maximum_minutes, target_minutes):
    baseline_time, baseline = nearest_snapshot(
        history, now, minimum_minutes, maximum_minutes, target_minutes
    )
    if not baseline:
        return None, None, None
    hours = (now - baseline_time).total_seconds() / 3600
    if hours <= 0:
        return None, None, None
    previous_views = baseline.get("views", {})
    per_video = {}
    total_gain = 0
    for video_id, views in current_views.items():
        if video_id in previous_views:
            gain = views - int(previous_views[video_id])
            per_video[video_id] = round(gain / hours)
            total_gain += gain
    subscriber_gain = None
    if current_subscribers is not None and baseline.get("subscribers") is not None:
        subscriber_gain = round(current_subscribers - int(baseline["subscribers"]))
    return round(total_gain / hours), per_video, subscriber_gain


def atomic_write(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="stats.", suffix=".json", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def main():
    api_key = os.environ.get("YT_API_KEY", "").strip()
    if not api_key:
        fail("Falta el secret YT_API_KEY en GitHub Actions.")
    try:
        with open(CONFIG, encoding="utf-8") as stream:
            config = json.load(stream)
    except Exception as exc:
        fail(f"No se pudo leer config.json: {exc}")
    channel_id = config.get("channel_id", "")
    if not channel_id.startswith("UC") or len(channel_id) != 24:
        fail("config.json contiene un channel_id inválido.")

    now = datetime.now(timezone.utc)
    channel = fetch_channel(channel_id, api_key)
    video_ids = fetch_upload_ids(channel_id, api_key)
    videos = fetch_videos(video_ids, api_key)
    videos.sort(key=lambda item: item["views"], reverse=True)

    history = update_history(load_history(), videos, channel["subscribers"], now)
    current_views = {video["id"]: video["views"] for video in videos}
    hour_views, per_video_hour, _ = growth_since(
        history, now, current_views, channel["subscribers"], 45, 75, 60
    )
    _, _, daily_subscribers = growth_since(
        history, now, current_views, channel["subscribers"], 1380, 1500, 1440
    )
    for video in videos:
        video["views_gained_last_hour"] = (
            per_video_hour.get(video["id"]) if per_video_hour else None
        )

    kst = now.astimezone(timezone(timedelta(hours=9)))
    stats = {
        "demo": False,
        "group": config.get("group", "YG NEXT MONSTER"),
        "channel_url": config.get("channel_url", "https://www.youtube.com/@YG_NEXTMONSTER"),
        "updated": now.isoformat().replace("+00:00", "Z"),
        "updated_kst_text": kst.strftime("%d %b %Y · %H:%M KST"),
        "channel": channel,
        "videos": videos,
        "total_video_views": sum(video["views"] for video in videos),
        "views_gained_last_hour": hour_views,
        "subscribers_gained_last_day": daily_subscribers,
        "growth_available": hour_views is not None,
        "socials": config.get("socials", []),
    }
    atomic_write(history, HISTORY)
    atomic_write(stats, OUTPUT)
    print(
        f"OK: {len(videos)} vídeos; {channel['subscribers'] or 'suscriptores ocultos'} "
        f"suscriptores; {stats['total_video_views']:,} vistas acumuladas."
    )


if __name__ == "__main__":
    main()
