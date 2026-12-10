#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for check_upstream.py: a fake GitHub API, no network.

  python3 -I -B -m unittest discover -s tools/upstream-check -p 'test_*.py'
"""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("check_upstream", HERE / "check_upstream.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def commit(sha, date, message, author="Private Person", email="private@example.com"):
    return {"sha": sha * 40 if len(sha) == 1 else sha, "commit": {
        "message": message, "author": {"name": author, "email": email, "date": date},
        "committer": {"name": author, "email": email, "date": date}}}


class FakeAPI:
    def __init__(self):
        self.calls = []
        self.data = {
            "repos/omacom/linux-aurora": {"default_branch": "integration/aurora-7.3", "pushed_at": "2026-12-10T13:43:58Z",
                                          "html_url": "https://github.com/omacom/linux-aurora", "archived": False},
            "repos/omacom/omarchy": {"default_branch": "master", "pushed_at": "2026-11-01T00:00:00Z",
                                     "html_url": "https://github.com/omacom/omarchy", "archived": False},
            "repos/omacom/linux-aurora/commits/integration%2Faurora-7.3": {"sha": "f" * 40},
            "repos/omacom/omarchy/commits/master": {"sha": "e" * 40},
            "repos/omacom/linux-aurora/releases?per_page=10": [
                {"tag_name": "7.3.0-2", "name": "7.3.0-2", "published_at": "2026-12-09T10:00:00Z",
                 "html_url": "https://github.com/omacom/linux-aurora/releases/tag/7.3.0-2", "prerelease": False},
                {"tag_name": "7.2.9-1", "name": "old", "published_at": "2026-11-20T10:00:00Z",
                 "html_url": "https://github.com/omacom/linux-aurora/releases/tag/7.2.9-1", "prerelease": False}],
            "repos/omacom/omarchy/releases?per_page=10": [],
        }
        self.commits = {
            "omacom/linux-aurora": [commit("a", "2026-12-09T10:00:00Z", "arm64: dts: t6050: fix HDMI PHY core size\n\nlong body"),
                                    commit("b", "2026-12-08T10:00:00Z", "ci: bump runner"),
                                    commit("c", "2026-12-07T10:00:00Z", "drm/apple: enable s2idle on J716c")],
            "omacom/omarchy": [],
        }

    def __call__(self, path):
        self.calls.append(path)
        for name, commits in self.commits.items():
            if path.startswith(f"repos/{name}/commits?"):
                return commits if "page=1" in path else []
        if path.startswith("search/issues"):
            return {"items": [{"number": 12, "title": "J716c sleep never resumes", "state": "open",
                               "updated_at": "2026-12-09T00:00:00Z", "html_url": "https://github.com/x/y/issues/12",
                               "user": {"login": "someone"}},
                              {"number": 13, "title": "Typo in README", "state": "closed", "pull_request": {},
                               "updated_at": "2026-12-09T00:00:00Z", "html_url": "https://github.com/x/y/pull/13"}]}
        return self.data.get(path)


class Check(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir = Path(self.temp.name)
        self.watch = self.dir / "watch.json"
        self.watch.write_text(json.dumps({"repos": [
            {"repo": "omacom/linux-aurora", "why": "Omarchy's Aurora kernel"},
            {"repo": "omacom/omarchy", "why": "Omarchy itself"},
            {"repo": "gone/away", "why": "a removed repo"},
            {"repo": "not a name", "why": "bad"}],
            "keywords": ["t6050", "j716", "hdmi", "s2idle", "sleep"]}))
        self.baseline = self.dir / "baseline.json"
        self.reports = self.dir / "reports"

    def run_main(self, *extra):
        api = FakeAPI()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = check.main(["--watch", str(self.watch), "--baseline", str(self.baseline), "--reports",
                               str(self.reports), *extra], api=api, now="2026-12-10T20:00:00Z", pause=lambda s: None)
        return code, out.getvalue(), api

    def test_the_report_marks_keywords_and_skips_people(self):
        code, report, api = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("Changes since 2026-11-26", report)  # 14 days back without a baseline
        self.assertIn("**Release 7.3.0-2** 2026-12-09", report)
        self.assertNotIn("7.2.9-1", report)
        self.assertIn("3 commits, 2 with a watched keyword", report)
        self.assertIn("★ arm64: dts: t6050: fix HDMI PHY core size", report)
        self.assertIn("★ drm/apple: enable s2idle on J716c", report)
        self.assertNotIn("ci: bump runner", report)  # only matches are listed when there are any
        self.assertIn("## Quiet\n\nomacom/omarchy", report)
        self.assertIn("gone/away", report)
        self.assertIn("not reachable", report)
        self.assertIn("not an owner/name", report)
        for private in ("Private Person", "private@example.com", "someone"):
            self.assertNotIn(private, report)
        self.assertTrue(any(c.startswith("repos/omacom/linux-aurora/commits?sha=integration%2Faurora-7.3&since=2026-11-26")
                            for c in api.calls))
        self.assertFalse(any(c.startswith("search/") for c in api.calls))
        self.assertFalse(self.baseline.exists())

    def test_save_moves_the_baseline_and_keeps_the_report(self):
        code, _, _ = self.run_main("--save")
        self.assertEqual(code, 0)
        saved = json.loads(self.baseline.read_text())
        self.assertEqual(saved["checked"], "2026-12-10T20:00:00Z")
        self.assertEqual(saved["repos"]["omacom/linux-aurora"], {"branch": "integration/aurora-7.3", "head": "f" * 40,
                                                                  "pushed_at": "2026-12-10T13:43:58Z"})
        self.assertNotIn("gone/away", saved["repos"])
        self.assertTrue((self.reports / "2026-12-10.md").exists())
        _, report, api = self.run_main()
        self.assertIn("Changes since 2026-12-10", report)
        self.assertTrue(any("since=2026-12-10T20:00:00Z" in c for c in api.calls))
        self.run_main("--save")
        self.assertTrue((self.reports / "2026-12-10-200000.md").exists())

    def test_issues_are_listed_when_asked(self):
        _, report, api = self.run_main("--issues", "--since", "2026-12-01")
        self.assertIn("Changes since 2026-12-01", report)
        self.assertIn("Issue [#12](https://github.com/x/y/issues/12) (open, 2026-12-09) ★ J716c sleep never resumes", report)
        self.assertNotIn("Typo in README", report)
        self.assertTrue(any(c.startswith("search/issues?q=repo%3Aomacom/linux-aurora%20updated%3A%3E%3D2026-12-01") for c in api.calls))

    def test_bad_since_is_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_main("--since", "December")

    def test_the_watch_list_is_valid(self):
        watch = json.loads((check.WATCH).read_text())
        names = [entry["repo"] for entry in watch["repos"]]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all(check.NAME.fullmatch(name) and entry.get("why") for name, entry in zip(names, watch["repos"])))
        self.assertIsNotNone(check.matcher(watch["keywords"]))


if __name__ == "__main__":
    unittest.main()
