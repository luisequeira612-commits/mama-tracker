import unittest
from datetime import datetime, timedelta, timezone

from scripts.update import (
    fetch_upload_ids,
    growth_since,
    update_history,
)


class UploadPlaylistTests(unittest.TestCase):
    def test_channel_id_maps_to_uploads_playlist(self):
        calls = []

        def fake_api(resource, params, api_key):
            calls.append((resource, params))
            return {
                "items": [{"contentDetails": {"videoId": "abcdefghijk"}}]
            }

        import scripts.update as update
        original = update.api_get
        update.api_get = fake_api
        try:
            ids = fetch_upload_ids("UCoIxDbJxrYmARUNxHRsZuYw", "not-a-real-key")
        finally:
            update.api_get = original

        self.assertEqual(ids, ["abcdefghijk"])
        self.assertEqual(calls[0][1]["playlistId"], "UUoIxDbJxrYmARUNxHRsZuYw")


class GrowthTests(unittest.TestCase):
    def test_hourly_video_and_channel_growth(self):
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        history = {"snapshots": [{
            "captured_at": (now - timedelta(minutes=60)).isoformat().replace("+00:00", "Z"),
            "subscribers": 420000,
            "views": {"AAAAAAAAAAA": 1000, "BBBBBBBBBBB": 500},
        }]}
        total, per_video, subscribers = growth_since(
            history, now, {"AAAAAAAAAAA": 1600, "BBBBBBBBBBB": 800},
            420100, 45, 75, 60
        )
        self.assertEqual(total, 900)
        self.assertEqual(per_video, {"AAAAAAAAAAA": 600, "BBBBBBBBBBB": 300})
        self.assertEqual(subscribers, 100)

    def test_daily_growth_waits_for_a_full_day_baseline(self):
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        history = {"snapshots": [{
            "captured_at": (now - timedelta(minutes=60)).isoformat().replace("+00:00", "Z"),
            "subscribers": 1000,
            "views": {"AAAAAAAAAAA": 100},
        }]}
        total, per_video, subscribers = growth_since(
            history, now, {"AAAAAAAAAAA": 200}, 1100, 1380, 1500, 1440
        )
        self.assertIsNone(total)
        self.assertIsNone(per_video)
        self.assertIsNone(subscribers)

    def test_history_replaces_too_close_snapshot(self):
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        history = {"snapshots": [{
            "captured_at": (now - timedelta(minutes=2)).isoformat().replace("+00:00", "Z"),
            "subscribers": 1000,
            "views": {},
        }]}
        updated = update_history(history, [], 1001, now)
        self.assertEqual(len(updated["snapshots"]), 1)
        self.assertEqual(updated["snapshots"][0]["subscribers"], 1001)


if __name__ == "__main__":
    unittest.main()
