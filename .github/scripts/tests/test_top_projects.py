import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_projects as up  # noqa: E402


def proj(name, commits, last="2026-01-01T00:00:00+00:00"):
    return {"name": name, "commits_30d": commits, "last_commit": {"date": last}}


class PickTop(unittest.TestCase):
    def test_busiest_first_and_limited(self):
        ps = [proj("a", 2), proj("b", 9), proj("c", 5), proj("d", 7), proj("e", 1)]
        self.assertEqual([p["name"] for p in up.pick_top(ps, 3)], ["b", "d", "c"])

    def test_ties_go_to_most_recent_commit(self):
        ps = [proj("old", 4, "2026-01-01T00:00:00+00:00"), proj("new", 4, "2026-02-01T00:00:00+00:00")]
        self.assertEqual([p["name"] for p in up.pick_top(ps, 1)], ["new"])

    def test_quiet_projects_never_qualify(self):
        self.assertEqual(up.pick_top([proj("a", 0), proj("b", 0)], 4), [])

    def test_zero_count(self):
        self.assertEqual(up.pick_top([proj("a", 3)], 0), [])


class PinnedBoard(unittest.TestCase):
    def test_one_row_per_pinned_project_newest_first_and_ignores_unpinned(self):
        def p(name, date, pinned=True, sha="abc1234"):
            return {"name": name, "title": name.upper(), "url": "u", "pinned": pinned,
                    "last_commit": {"date": date, "message": "m", "sha": sha, "url": "c"}}
        top = [p("a", "2026-12-01T00:00:00+00:00"), p("b", "2026-12-05T00:00:00+00:00"),
               p("x", "2026-12-09T00:00:00+00:00", pinned=False), p("n", "2026-12-07T00:00:00+00:00", sha=None)]
        self.assertEqual([r["repo"] for r in up.pinned_board(top)], ["b", "a"])


class LeaderBoard(unittest.TestCase):
    def test_one_row_per_project_newest_first(self):
        feed = [{"repo": r, "date": d} for r, d in [
            ("a", "2026-12-01T10:00:00Z"), ("a", "2026-12-06T10:00:00Z"), ("b", "2026-12-05T10:00:00Z"),
            ("b", "2026-12-04T10:00:00Z"), ("c", "2026-11-01T10:00:00Z")]]
        board = up.leader_board(feed, 8)
        self.assertEqual([(c["repo"], c["date"][:10]) for c in board], [("a", "2026-12-06"), ("b", "2026-12-05"), ("c", "2026-11-01")])

    def test_limit(self):
        feed = [{"repo": str(i), "date": f"2026-12-0{i}T00:00:00Z"} for i in range(1, 6)]
        self.assertEqual([c["repo"] for c in up.leader_board(feed, 2)], ["5", "4"])


if __name__ == "__main__":
    unittest.main()
