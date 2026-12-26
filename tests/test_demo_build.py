import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_demo import ROOT, build, replace_once
from scout.tactical import demo, validate


class DemoBuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.output = self.root / "demo"

    def test_static_package(self):
        build(self.output)
        self.assertEqual(
            {p.name for p in self.output.iterdir()},
            {"index.html", "tactical.css", "tactical.js", "demo-data.json"},
        )
        html = (self.output / "index.html").read_text(encoding="utf-8")
        js = (self.output / "tactical.js").read_text(encoding="utf-8")
        self.assertEqual(html.count('href="./tactical.css"'), 1)
        self.assertEqual(html.count('src="./tactical.js"'), 1)
        self.assertNotIn('href="/tactical.css"', html)
        self.assertNotIn('src="/tactical.js"', html)
        self.assertIn("isn't endorsed by Riot Games", html)
        self.assertIn("Synthetic data only. No live advice.", html)
        self.assertEqual(js.count("fetch('./demo-data.json',"), 1)
        self.assertNotIn("fetch('/api/tactical',", js)
        self.assertEqual(
            (self.output / "tactical.css").read_bytes(),
            (ROOT / "web" / "tactical.css").read_bytes(),
        )
        data = json.loads((self.output / "demo-data.json").read_bytes())
        validate(data, "synthetic")
        self.assertEqual(data["mode"], "synthetic")
        self.assertEqual(data["team"], "Example Team")
        self.assertEqual(data, json.loads(json.dumps(demo())))

    def test_deterministic_with_empty_directory(self):
        self.output.mkdir()
        build(self.output)
        second = self.root / "second"
        build(second)
        for path in self.output.iterdir():
            self.assertEqual(path.read_bytes(), (second / path.name).read_bytes())

    def test_refuses_nonempty_directory(self):
        self.output.mkdir()
        existing = self.output / "index.html"
        existing.write_bytes(b"keep")
        with self.assertRaises(ValueError):
            build(self.output)
        self.assertEqual(list(self.output.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), b"keep")

    def test_refuses_symlink(self):
        target = self.root / "target"
        target.mkdir()
        try:
            self.output.symlink_to(target, target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        with self.assertRaises(ValueError):
            build(self.output)
        self.assertEqual(list(target.iterdir()), [])

    def test_requires_unique_replacement(self):
        for text in ("missing", "old old"):
            with self.assertRaises(ValueError):
                replace_once(text, "old", "new")
