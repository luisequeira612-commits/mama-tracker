import unittest
from scripts.diagnose_social_profiles import normalize_count, parse_profile_html

class PublicProfileParserTests(unittest.TestCase):
    def test_exact_count_from_meta_description(self):
        result = parse_profile_html('<meta property="og:description" content="YG NEXT MONSTER on Instagram: 12,345 followers, 10 posts"/>')
        self.assertEqual(result["status"], "candidate_found")
        self.assertEqual(result["candidate"]["value"], 12345)
        self.assertEqual(result["candidate"]["precision"], "exact")

    def test_rounded_count_is_approximate(self):
        result = parse_profile_html('<meta name="description" content="YG NEXT MONSTER 12.3K followers"/>')
        self.assertEqual(result["candidate"]["value"], 12300)
        self.assertEqual(result["candidate"]["precision"], "approximate")

    def test_reads_follower_count_from_embedded_next_data(self):
        html = '<script>window.__NEXT_DATA__ = {"props":{"pageProps":{"followerCount":1234}}};</script>'
        result = parse_profile_html(html)
        self.assertEqual(result["status"], "candidate_found")
        self.assertEqual(result["candidate"]["value"], 1234)
        self.assertEqual(result["candidate"]["field"], "followerCount")

    def test_does_not_treat_likes_as_followers(self):
        result = parse_profile_html('<meta name="description" content="12.3K likes and 100 posts"/>')
        self.assertEqual(result["status"], "no_public_counter")

    def test_detects_login_or_captcha_wall(self):
        result = parse_profile_html("<html>Verify you are human to continue</html>")
        self.assertEqual(result["status"], "blocked_or_login")

    def test_count_normalization(self):
        self.assertEqual(normalize_count("1.2M")["value"], 1200000)
        self.assertEqual(normalize_count(-1), None)

if __name__ == "__main__":
    unittest.main()
