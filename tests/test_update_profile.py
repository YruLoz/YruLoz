import datetime as dt
import importlib.util
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location("update_profile", Path(__file__).parents[1] / "scripts/update_profile.py")
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)


def fixture():
    dates = [dt.date(2026, 1, 4) + dt.timedelta(days=i) for i in range(7)]
    return {
        "user": {"contributionsCollection": {"contributionCalendar": {
            "totalContributions": 7,
            "weeks": [{"contributionDays": [
                {"date": str(date), "weekday": i, "contributionCount": count}
                for i, (date, count) in enumerate(zip(dates, [0, 2, 3, 0, 1, 1, 0]))
            ]}]
        }}},
        "merged": {"issueCount": 1, "nodes": [{
            "title": "Fix <tag> | [escape]", "number": 1, "url": "https://github.com/example/repo/pull/1",
            "state": "MERGED", "mergedAt": "2026-01-04T00:00:00Z", "updatedAt": "2026-01-05T00:00:00Z",
            "repository": {"nameWithOwner": "example/repo", "isPrivate": False}
        }]},
        "recent": {"issueCount": 0, "nodes": []},
    }


class DashboardTests(unittest.TestCase):
    def test_calendar_metrics_and_valid_svg(self):
        cal = fixture()["user"]["contributionsCollection"]["contributionCalendar"]
        self.assertEqual(profile.metrics(profile.calendar_rows(cal)), (7, 2, 3, 1.0, 4))
        svg = profile.landscape(cal)
        root = ET.fromstring(svg)
        self.assertEqual(len(root.findall("{http://www.w3.org/2000/svg}g")), 7)
        self.assertIn("7 GitHub contributions", svg)
        self.assertNotIn("nan", svg.lower())

    def test_all_zero_calendar(self):
        cal = fixture()["user"]["contributionsCollection"]["contributionCalendar"]
        for day in cal["weeks"][0]["contributionDays"]:
            day["contributionCount"] = 0
        self.assertEqual(profile.metrics(profile.calendar_rows(cal)), (0, 0, 0, 0, 0))
        ET.fromstring(profile.landscape(cal))

    def test_table_escaping_and_private_filter(self):
        pr = fixture()["merged"]["nodes"][0]
        table = profile.pr_table([pr, {**pr, "repository": {"nameWithOwner": "hidden/repo", "isPrivate": True}}])
        self.assertIn("&lt;tag&gt;", table)
        self.assertIn(r"\|", table)
        self.assertNotIn("hidden", table)
        self.assertIn("🟢 Merged", table)

    def test_update_preserves_static_text_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets").mkdir()
            readme = "Static intro\n" + "\n".join(f"<!-- {name}:start -->\nold\n<!-- {name}:end -->" for name in ["live-summary", "live-calendar", "live-activity"]) + "\nStatic footer\n"
            (root / "README.md").write_text(readme, encoding="utf-8")
            profile.update(fixture(), root)
            first = (root / "README.md").read_bytes()
            svg = (root / "assets/contribution-landscape.svg").read_bytes()
            profile.update(fixture(), root)
            self.assertEqual(first, (root / "README.md").read_bytes())
            self.assertEqual(svg, (root / "assets/contribution-landscape.svg").read_bytes())
            self.assertIn(b"Static intro", first)
            self.assertIn(b"Static footer", first)

    def test_missing_marker_stops_before_writing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "assets").mkdir()
            (root / "README.md").write_text("No markers", encoding="utf-8")
            with self.assertRaises(ValueError):
                profile.update(fixture(), root)
            self.assertFalse((root / "assets/contribution-landscape.svg").exists())


if __name__ == "__main__":
    unittest.main()
