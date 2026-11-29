#!/usr/bin/env python3
"""Collect public social follower counts without bypassing platform controls.

Only adapters with a documented, unauthenticated public read are enabled.
Unsupported platforms remain visible with an explanatory status.
"""
import json
import os
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(ROOT, "config.json")
OUTPUT = os.path.join(ROOT, "docs", "social_stats.json")
HISTORY = os.path.join(ROOT, "data", "social_history.json")
BILIBILI_API = "https://api.bilibili.com/x/relation/stat"


def now_utc():
    return datetime.now(timezone.utc)


def iso_utc(value):
    return value.isoformat().replace("+00:00", "Z")


def parse_bilibili_followers(payload):
    if not isinstance(payload, dict) or payload.get("code") != 0:
        message = payload.get("message") if isinstance(payload, dict) else None
        raise ValueError(message or "Respuesta no válida de Bilibili")
    data = payload.get("data")
    if not isinstance(data, dict) or "follower" not in data:
        raise ValueError("Bilibili no devolvió el contador de seguidores")
    followers = int(data["follower"])
    if followers < 0:
        raise ValueError("Contador de seguidores inválido")
    return followers


def fetch_bilibili_followers(uid):
    query = urllib.parse.urlencode({"vmid": str(uid)})
    request = urllib.request.Request(
        f"{BILIBILI_API}?{query}",
        headers={
            "User-Agent": "YG-NEXT-MONSTER-Tracker/1.0 (public profile statistics)",
            "Referer": f"https://space.bilibili.com/{uid}",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return parse_bilibili_followers(payload)


def read_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


def atomic_write(data, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="socials.", suffix=".json", dir=os.path.dirname(path))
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


def previous_snapshot(history, platform_id):
    for snapshot in reversed(history.get("snapshots", [])):
        if platform_id in snapshot.get("followers", {}):
            return snapshot
    return None


def build_social_stats(config, previous, history, now):
    previous_by_id = {item.get("id"): item for item in previous.get("socials", [])}
    socials = []
    snapshot_values = {}
    timestamp = iso_utc(now)

    for item in config.get("socials", []):
        name = item["name"]
        platform_id = name.lower()
        old = previous_by_id.get(platform_id, {})
        result = {
            "id": platform_id,
            "name": name,
            "url": item["url"],
            "handle": item.get("handle", ""),
            "followers": old.get("followers"),
            "followers_gained_since_previous": None,
            "status": "permission_required",
            "last_attempt_at": timestamp,
            "last_success_at": old.get("last_success_at"),
            "source": None,
            "note": "La plataforma requiere autorización o permisos que no están configurados.",
        }

        if platform_id == "bilibili":
            try:
                followers = fetch_bilibili_followers(item.get("platform_id", ""))
                prior = previous_snapshot(history, platform_id)
                gain = None
                if prior and platform_id in prior.get("followers", {}):
                    gain = followers - int(prior["followers"][platform_id])
                result.update({
                    "followers": followers,
                    "followers_gained_since_previous": gain,
                    "status": "ok",
                    "last_success_at": timestamp,
                    "source": "Bilibili public relation statistics endpoint",
                    "note": "Contador público consultado sin iniciar sesión.",
                })
                snapshot_values[platform_id] = followers
            except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError):
                result["status"] = "stale" if old.get("followers") is not None else "unavailable"
                result["note"] = (
                    "No se pudo verificar el contador en esta consulta. "
                    "Se conserva el último dato válido, si existe."
                )
        elif platform_id == "tiktok":
            result["note"] = "La API oficial exige autorización del titular; no se automatiza scraping."
        elif platform_id == "facebook":
            result["note"] = "El acceso a métricas públicas requiere permisos de Meta y revisión de la aplicación."
        elif platform_id == "instagram":
            result["note"] = "No hay acceso oficial gratuito para consultar este perfil ajeno sin permisos."
        elif platform_id == "x":
            result["note"] = "La consulta automatizada requiere acceso API autorizado; no se extrae la página."
        elif platform_id == "weibo":
            result["note"] = "La API de perfiles requiere OAuth y no garantiza datos de cuentas no autorizadas."

        socials.append(result)

    if snapshot_values:
        snapshots = history.setdefault("snapshots", [])
        day = now.date().isoformat()
        existing_index = next(
            (i for i, item in enumerate(snapshots)
             if item.get("captured_at", "").startswith(day)),
            None,
        )
        snapshot = {"captured_at": timestamp, "followers": snapshot_values}
        if existing_index is None:
            snapshots.append(snapshot)
        else:
            snapshots[existing_index] = snapshot
        history["snapshots"] = snapshots[-400:]

    return {
        "updated": timestamp,
        "timezone": "Asia/Seoul",
        "scheduled_time": "00:00 KST",
        "socials": socials,
    }, history


def main():
    config = read_json(CONFIG, {})
    previous = read_json(OUTPUT, {"socials": []})
    history = read_json(HISTORY, {"snapshots": []})
    stats, history = build_social_stats(config, previous, history, now_utc())
    atomic_write(history, HISTORY)
    atomic_write(stats, OUTPUT)
    for item in stats["socials"]:
        value = item["followers"] if item["followers"] is not None else "sin dato"
        print(f"{item['name']}: {value} [{item['status']}] — {item['note']}")


if __name__ == "__main__":
    main()
