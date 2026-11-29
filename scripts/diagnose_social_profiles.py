#!/usr/bin/env python3
"""One-shot, low-frequency diagnostics of public social profile HTML.

No login, cookies, proxies, browser impersonation, private APIs or retries.
This diagnostic never writes production follower snapshots.
"""
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config.json"
OUT = ROOT / "social-diagnostic.json"
TIMEOUT = 15
MAX_BYTES = 2_500_000
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; YGNextMonsterTracker/1.0; +https://github.com/luisequeira612-commits/yg-next-monster-tracker)",
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.8,es;q=0.5",
}

class MetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.title = False
        self.title_text = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "meta":
            key = (attrs.get("property") or attrs.get("name") or "").lower()
            value = attrs.get("content", "")
            if key and value:
                self.meta[key] = value
        if tag.lower() == "title":
            self.title = True
    def handle_endtag(self, tag):
        if tag.lower() == "title":
            self.title = False
    def handle_data(self, data):
        if self.title:
            self.title_text.append(data)

def normalize_count(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        n = int(value)
        return {"value": n, "precision": "exact"} if n >= 0 else None
    if not isinstance(value, str):
        return None
    raw = value.strip().replace(",", "").replace(" ", "")
    m = re.fullmatch(r"(\d+(?:\.\d+)?)([KMB])?", raw, re.I)
    if not m:
        return None
    number = float(m.group(1))
    suffix = (m.group(2) or "").upper()
    multiplier = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}[suffix]
    count = int(number * multiplier)
    return {"value": count, "precision": "exact" if not suffix and number.is_integer() else "approximate"}

COUNT_KEYS = {
    "follower_count", "followers_count", "followercount", "followerscount",
    "fans_count", "fanscount", "follow_count",
}
BLOCK_MARKERS = ("captcha", "verify you are human", "unusual traffic", "security check",
                 "challenge-platform", "login to continue", "log in to continue")

def walk_json(value, found):
    if isinstance(value, dict):
        for key, child in value.items():
            normalized = re.sub(r"[^a-z]", "", str(key).lower())
            if normalized in COUNT_KEYS:
                parsed = normalize_count(child)
                if parsed:
                    found.append({"value": parsed["value"], "precision": parsed["precision"],
                                  "field": str(key)})
            walk_json(child, found)
    elif isinstance(value, list):
        for child in value:
            walk_json(child, found)

def parse_profile_html(html):
    parser = MetaParser()
    parser.feed(html)
    text = (html or "").lower()
    if any(marker in text for marker in BLOCK_MARKERS):
        return {"status": "blocked_or_login", "title": "".join(parser.title_text)[:180]}
    candidates = []
    for key, value in parser.meta.items():
        if key in ("description", "og:description", "twitter:description"):
            # Only accept a number explicitly adjacent to follower/fan terminology.
            match = re.search(r"(\d+(?:[.,]\d+)?\s*[KMB]?)\s+(?:followers?|seguidores|fans)", value, re.I)
            if match:
                parsed = normalize_count(match.group(1).replace(",", ""))
                if parsed:
                    candidates.append({**parsed, "field": key, "evidence": value[:220]})
    for match in re.finditer(r"<script[^>]*type=[\"']application/ld\+json[\"'][^>]*>(.*?)</script>", html, re.I | re.S):
        try:
            data = json.loads(match.group(1))
        except (ValueError, TypeError):
            continue
        found = []
        walk_json(data, found)
        candidates.extend(found)
    # Inspect common publicly embedded state objects without executing JavaScript.
    state_pattern = re.compile(
        r"(?:window\\.)?(?:__NEXT_DATA__|SIGI_STATE|__UNIVERSAL_DATA_FOR_REHYDRATION__|ytInitialData)\\s*=\\s*",
        re.I,
    )
    decoder = json.JSONDecoder()
    for match in state_pattern.finditer(html):
        try:
            data, _ = decoder.raw_decode(html[match.end():])
        except (ValueError, TypeError):
            continue
        found = []
        walk_json(data, found)
        candidates.extend(found)
    unique = {}
    for item in candidates:
        key = (item["value"], item["precision"], item.get("field"))
        unique[key] = item
    candidates = list(unique.values())
    if len(candidates) == 1:
        return {"status": "candidate_found", "candidate": candidates[0],
                "title": "".join(parser.title_text)[:180]}
    if len(candidates) > 1:
        return {"status": "ambiguous", "candidates": candidates[:10],
                "title": "".join(parser.title_text)[:180]}
    return {"status": "no_public_counter", "title": "".join(parser.title_text)[:180],
            "meta_description": parser.meta.get("description", "")[:220]}

def inspect_profile(item):
    result = {"platform": item["name"], "url": item["url"]}
    request = urllib.request.Request(item["url"], headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            status = response.status
            content_type = response.headers.get("Content-Type", "")
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                return {**result, "status": "response_too_large", "http_status": status,
                        "content_type": content_type}
        if "html" not in content_type.lower() and "text" not in content_type.lower():
            return {**result, "status": "non_html_response", "http_status": status,
                    "content_type": content_type}
        decoded = body.decode("utf-8", errors="replace")
        parsed = parse_profile_html(decoded)
        return {**result, "http_status": status, "content_type": content_type, **parsed}
    except urllib.error.HTTPError as exc:
        state = "rate_limited" if exc.code == 429 else "access_denied" if exc.code in (401, 403) else "http_error"
        return {**result, "status": state, "http_status": exc.code}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {**result, "status": "request_error", "error_type": type(exc).__name__}

def main():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    results = []
    for item in config.get("socials", []):
        if item.get("name", "").lower() == "bilibili":
            continue
        results.append(inspect_profile(item))
    report = {"checked_at": datetime.now(timezone.utc).isoformat(),
              "mode": "single public HTTP request per profile; no authentication or retries",
              "results": results}
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for item in results:
        print(f'{item["platform"]}: {item.get("status", "unknown")} '
              f'(HTTP {item.get("http_status", "n/a")})')

if __name__ == "__main__":
    main()
