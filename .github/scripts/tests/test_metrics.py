import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_projects as up  # noqa: E402
import weekly_recap as wr  # noqa: E402

ET, UTC = ZoneInfo("America/New_York"), timezone.utc
NOW = datetime(2026, 12, 6, 14, 0, tzinfo=UTC)
TOTALS = {"stars": 10, "followers": 5, "forks": 2, "most_starred": None}


def ago(days):
    return NOW - timedelta(days=days, hours=1)


class BuildMetrics(unittest.TestCase):
    def test_first_run_has_star_gains_but_no_follower_change(self):
        m, hist = up.build_metrics(NOW, ET, TOTALS, [ago(1), ago(3), ago(20), ago(200)], None, {})
        self.assertEqual((m["stars_7d"], m["stars_30d"]), (2, 3))
        self.assertIsNone(m["followers_7d"])
        self.assertIsNone(m["views_14d"])
        self.assertEqual(sum(m["stars_trend"]), 3)  # the 200-day-old star is outside 12 weeks
        self.assertEqual(hist["days"]["2026-12-06"], {"stars": 10, "followers": 5, "forks": 2})

    def test_follower_change_uses_latest_snapshot_old_enough(self):
        history = {"days": {"2026-11-01": {"stars": 1, "followers": 1, "forks": 0},
                            "2026-11-28": {"stars": 8, "followers": 3, "forks": 2},
                            "2026-12-03": {"stars": 9, "followers": 4, "forks": 2}}}
        m, _ = up.build_metrics(NOW, ET, TOTALS, [], None, history)
        self.assertEqual(m["followers_7d"], 2)   # vs Nov 28 (Dec 3 is too recent)
        self.assertEqual(m["followers_30d"], 4)  # vs Nov 1

    def test_views_merge_history_and_window(self):
        history = {"views": {"2026-11-01": {"count": 99, "uniques": 9}, "2026-11-30": {"count": 4, "uniques": 1}}}
        m, hist = up.build_metrics(NOW, ET, TOTALS, [], {"2026-12-05": {"count": 6, "uniques": 2}}, history)
        self.assertEqual(m["views_14d"], 10)
        self.assertIn("2026-11-01", hist["views"])

    def test_refused_star_lists_fall_back_to_snapshots(self):
        history = {"days": {"2026-11-01": {"stars": 7, "followers": 5, "forks": 2}}}
        m, _ = up.build_metrics(NOW, ET, TOTALS, None, None, history)
        self.assertEqual((m["stars_7d"], m["stars_30d"]), (3, 3))
        self.assertIsNone(m["stars_trend"])
        m, _ = up.build_metrics(NOW, ET, TOTALS, None, None, {})
        self.assertIsNone(m["stars_30d"])
        self.assertIn("**10** stars", up.render_metrics(m))

    def test_readme_line(self):
        m, _ = up.build_metrics(NOW, ET, TOTALS, [ago(2)], None, {})
        line = up.render_metrics(m)
        self.assertIn("★ **10** stars (+1 this month)", line)
        self.assertIn("**5** followers", line)
        self.assertNotIn("views", line)


class RecapMetrics(unittest.TestCase):
    def test_stars_and_followers_rows(self):
        weekly = {"weeks": {"2026-11-30": {"commits": 3, "projects": 1, "active_days": 1, "claude_commits": 0, "top_project": None}}}
        metrics = {"days": {"2026-11-29": {"stars": 8, "followers": 4, "forks": 1},
                            "2026-12-06": {"stars": 11, "followers": 4, "forks": 1}}}
        _, body = wr.build_recap(weekly, [], date(2026, 12, 7), ET, metrics)
        self.assertIn("| Stars | 11 (+3 this week) |", body)
        self.assertIn("| Followers | 4 (+0 this week) |", body)
        _, body = wr.build_recap(weekly, [], date(2026, 12, 7), ET, None)
        self.assertNotIn("Stars", body)


if __name__ == "__main__":
    unittest.main()
