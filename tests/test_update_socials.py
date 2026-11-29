import unittest
from unittest.mock import patch
from datetime import datetime, timezone

from scripts.update_socials import (
    build_social_stats,
    parse_bilibili_followers,
)


class BilibiliResponseTests(unittest.TestCase):
    def test_parses_public_follower_count(self):
        self.assertEqual(parse_bilibili_followers({"code": 0, "data": {"follower": 12345}}), 12345)

    def test_rejects_api_error(self):
        with self.assertRaises(ValueError):
            parse_bilibili_followers({"code": -352, "message": "risk control"})

    def test_rejects_missing_count(self):
        with self.assertRaises(ValueError):
            parse_bilibili_followers({"code": 0, "data": {}})

    def test_rejects_negative_count(self):
        with self.assertRaises(ValueError):
            parse_bilibili_followers({"code": 0, "data": {"follower": -1}})


class SocialSnapshotTests(unittest.TestCase):
    @patch("scripts.update_socials.fetch_bilibili_followers", return_value=2500)
    def test_success_and_growth_are_recorded(self, fetch):
        config = {"socials": [
            {"name": "Bilibili", "url": "https://space.bilibili.com/1", "handle": "Group", "platform_id": "1"},
            {"name": "TikTok", "url": "https://tiktok.com/@group", "handle": "@group"},
        ]}
        previous = {"socials": []}
        history = {"snapshots": [{
            "captured_at": "2026-11-28T15:00:00Z",
            "followers": {"bilibili": 2400},
        }]}
        now = datetime(2026, 11, 29, 15, 0, tzinfo=timezone.utc)
        stats, updated_history = build_social_stats(config, previous, history, now)
        bilibili = stats["socials"][0]
        tiktok = stats["socials"][1]
        self.assertEqual(bilibili["followers"], 2500)
        self.assertEqual(bilibili["followers_gained_since_previous"], 100)
        self.assertEqual(bilibili["status"], "ok")
        self.assertEqual(tiktok["status"], "permission_required")
        self.assertEqual(updated_history["snapshots"][-1]["followers"]["bilibili"], 2500)
        fetch.assert_called_once_with("1")

    @patch("scripts.update_socials.fetch_bilibili_followers", side_effect=OSError("blocked"))
    def test_failed_fetch_preserves_last_valid_count(self, fetch):
        config = {"socials": [
            {"name": "Bilibili", "url": "https://space.bilibili.com/1", "platform_id": "1"}
        ]}
        previous = {"socials": [{
            "id": "bilibili", "followers": 2400, "last_success_at": "2026-11-28T15:00:00Z"
        }]}
        stats, _ = build_social_stats(config, previous, {"snapshots": []},
                                      datetime(2026, 11, 29, 15, 0, tzinfo=timezone.utc))
        item = stats["socials"][0]
        self.assertEqual(item["followers"], 2400)
        self.assertEqual(item["status"], "stale")
        self.assertEqual(item["last_success_at"], "2026-11-28T15:00:00Z")


if __name__ == "__main__":
    unittest.main()
