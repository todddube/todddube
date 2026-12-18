import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import profile_cards as pc  # noqa: E402

WEEK = {
    "label": "WK 49", "start": "2026-11-30", "end": "2026-12-06", "today_index": 6, "score": 121,
    "projects": 11, "active_days": 4, "claude_pct": 90, "streak": 4, "days": [0, 0, 0, 5, 30, 60, 26],
    "hi_score": {"score": 121, "start": "2026-11-30", "label": "WK 49"},
    "trend": [{"start": "x", "score": n} for n in (0, 2, 4, 6, 13, 15, 10, 41, 16, 11, 0, 121)],
    "last_week": {"label": "WK 48", "score": 16, "projects": 4, "claude_pct": 50,
                  "top_project": {"title": "A very long project title " * 4, "commits": 6}},
}
METRICS = {"stars": 3, "followers": 8, "forks": 0, "stars_30d": 2, "followers_30d": None, "views_14d": None,
           "most_starred": {"title": "Vibe <Stats> & co", "stars": 1, "url": "https://github.com/x/y"}}
DATA = {"generated_at": "2026-12-06T15:00:00+00:00", "owner": "todddube", "metrics": METRICS, "week": WEEK}


class Cards(unittest.TestCase):
    def setUp(self):
        self.cards = pc.build_cards(DATA, "1.2.3")

    def test_every_card_in_both_themes_is_valid_svg(self):
        names = {n.rsplit("-", 1)[0] for n in self.cards}
        self.assertTrue({"top", "stats", "hero", "score", "h-leader-board"} <= names)
        for name, content in self.cards.items():
            with self.subTest(name):
                ET.fromstring(content)
                self.assertTrue(name.replace(".svg", "").endswith(("-dark", "-light")))
                self.assertIn("prefers-reduced-motion", content)
                self.assertIn("data:font/woff;base64,", content)

    def test_data_lands_on_the_cards(self):
        self.assertIn(">000003<", self.cards["stats-dark.svg"])
        self.assertIn("+2 / 30d", self.cards["stats-dark.svg"])
        self.assertIn("Vibe &lt;Stats&gt; &amp; co", self.cards["stats-dark.svg"])  # escaped
        self.assertIn(">000121<", self.cards["score-light.svg"])
        self.assertIn("NEW HI-SCORE", self.cards["score-light.svg"])
        self.assertIn("SITE v1.2.3", self.cards["top-dark.svg"])
        self.assertIn("Dec 6, 2026", self.cards["top-dark.svg"])
        self.assertIn("...", self.cards["score-dark.svg"])  # long last-week line is trimmed

    def test_cards_skip_missing_data(self):
        cards = pc.build_cards({"generated_at": DATA["generated_at"], "owner": "x"})
        self.assertNotIn("stats-dark.svg", cards)
        self.assertNotIn("score-dark.svg", cards)

    def test_picture_follows_theme_and_escapes_alt(self):
        html = pc.picture("todddube", "stats", 'Say "hi"', "https://github.com/todddube")
        self.assertIn('media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/todddube/todddube/main/assets/profile/stats-dark.svg"', html)
        self.assertIn("stats-light.svg", html)
        self.assertIn('alt="Say &quot;hi&quot;"', html)
        self.assertTrue(html.startswith('<a href="https://github.com/todddube">'))


if __name__ == "__main__":
    unittest.main()


class Animated(unittest.TestCase):
    def test_ticker_is_ascii_looping_and_respects_reduced_motion(self):
        import profile_cards as pc
        feed = [{"title": "Wlprz", "message": "Fix café ✨ bug"}, {"title": "claudeMon", "message": "x" * 200}]
        out = pc.card_ticker(feed, pc.THEMES["dark"])
        self.assertIn("NOW PLAYING", out)
        self.assertIn("@keyframes tick", out)
        self.assertIn("prefers-reduced-motion", out)
        self.assertNotIn("✨", out)
        self.assertIn("...", out)

    def test_ticker_survives_an_empty_feed(self):
        import profile_cards as pc
        self.assertIn("Nothing committed lately", pc.card_ticker([], pc.THEMES["light"]))

    def test_hero_has_stars_and_ball(self):
        import profile_cards as pc
        out = pc.card_hero(pc.THEMES["dark"])
        self.assertIn("class=\"tw0\"", out)
        self.assertIn("class=\"bounce\"", out)
