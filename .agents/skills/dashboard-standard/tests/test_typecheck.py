"""python -m unittest discover -s tests -v  (integration test needs playwright + Chrome/Chromium)"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import typecheck as tc  # noqa: E402


class Unit(unittest.TestCase):
    def test_bind_units_text_only(self):
        src = '<p title="128 GB">128 GB, 6.4 Gbps</p><script>x="128 GB"</script>'
        out = tc.bind_units(src)
        self.assertIn(">128&nbsp;GB, 6.4&nbsp;Gbps<", out)
        self.assertIn('title="128 GB"', out)
        self.assertIn('x="128 GB"', out)

    def test_patch_idempotent(self):
        once = tc.apply_patch("<head></head><p>1 ms</p>", "p{line-height:1.5!important}")
        twice = tc.apply_patch(once, "")
        self.assertEqual(once, twice)
        self.assertEqual(twice.count(tc.PATCH_ID), 1)

    def test_exit_code(self):
        warn = [{"sev": "warn"}]
        self.assertEqual(tc.exit_code(warn, "error"), 0)
        self.assertEqual(tc.exit_code(warn, "warn"), 1)


class Integration(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        shutil.copy(ROOT / "tests/fixtures/bad.html", self.d / "d.html")
        self.args = [str(self.d / "d.html"), "--out", str(self.d / "out"), "--fix"]

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_dry_run_writes_nothing(self):
        self.assertEqual(tc.main(self.args + ["--dry-run"]), 0)
        self.assertEqual([p.name for p in self.d.iterdir()], ["d.html"])

    def test_template_is_clean(self):
        code = tc.main([str(ROOT / "assets/template.html"), "--out", str(self.d / "t"), "--fail-on", "warn"])
        self.assertEqual(code, 0)

    def test_detect_fix_cache(self):
        original = (self.d / "d.html").read_bytes()
        code = tc.main(self.args)
        r = json.loads((self.d / "out/report.json").read_text(encoding="utf-8"))
        before, after = r["before"]["summary"], r["after"]["summary"]
        for rule in [f"R{i:02d}" for i in range(1, 14)]:
            self.assertIn(rule, before)
        for rule in ("R01", "R02", "R04", "R05", "R06", "R08", "R09"):
            self.assertNotIn(rule, after)
        self.assertIn("R12", after)  # colour is a design decision: never auto-fixed
        self.assertEqual(code, 1)
        self.assertEqual((self.d / "d.html").read_bytes(), original)
        self.assertTrue((self.d / "out/compare_390.png").exists())
        stamp = (self.d / "out/report.json").stat().st_mtime_ns
        self.assertEqual(tc.main(self.args), code)
        self.assertEqual((self.d / "out/report.json").stat().st_mtime_ns, stamp)


if __name__ == "__main__":
    unittest.main()
