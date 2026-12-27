import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import update_projects as up  # noqa: E402
import validate_config as vc  # noqa: E402


def commit(sha, days=1, parents=1):
    return {"sha": sha, "parents": [{}] * parents, "html_url": f"https://github.com/them/app/commit/{sha}",
            "commit": {"message": f"fix {sha}\n\nbody", "author": {"date": (up.NOW - timedelta(days=days)).isoformat()}}}


def fake_get(path, **params):
    if path == "/repos/them/app":
        return {"name": "app", "owner": {"login": "them"}, "default_branch": "main",
                "html_url": "https://github.com/them/app", "stargazers_count": 3, "language": "Swift"}
    if path.endswith("/commits"):
        assert params["author"] == "me"
        return [commit("a"), commit("m", parents=2)] if params["sha"] == "main" else [commit("a"), commit("b", 40)]
    if path == "/search/issues":
        return {"total_count": 2}
    return None


class Coop(unittest.TestCase):
    def test_counts_my_commits_once_across_branches(self):
        entry = {"repo": "them/app", "branch": "next", "image": "a b.png", "image_ref": "abc"}
        with mock.patch.object(up, "get", fake_get):
            p = up.build_coop(entry, "me", {})
        self.assertEqual(sum(p["activity"]), 2)
        self.assertEqual(p["commits_30d"], 1)
        self.assertEqual(p["merged_prs"], 2)
        self.assertEqual((p["last_commit"]["sha"], p["last_commit"]["message"]), ("a", "fix a"))
        self.assertEqual(p["image"], "https://raw.githubusercontent.com/them/app/abc/a%20b.png")

    def test_missing_repo(self):
        with mock.patch.object(up, "get", lambda *a, **k: None):
            self.assertIsNone(up.build_coop({"repo": "them/gone"}, "me", {}))

    def test_config_errors(self):
        errors, warnings = vc.check_coop([{"repo": "noslash"}, {"repo": "a/b", "links": [{"label": "x"}], "oops": "y"}])
        self.assertEqual((len(errors), len(warnings)), (2, 1))


if __name__ == "__main__":
    unittest.main()
