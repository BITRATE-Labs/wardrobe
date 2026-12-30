from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wardrobe.cli import main


class TerminalTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def call(self, *args, exit_code=0, name="inventory"):
        out, error = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(error):
            code = main(["--library", str(self.root / name), "--json", *map(str, args)])
        self.assertEqual(code, exit_code, error.getvalue())
        return json.loads(error.getvalue() if exit_code else out.getvalue())

    def test_scripted_edit_and_recovery(self):
        file = self.root / "piece.blend"
        file.write_bytes(b"mock input")
        self.call("add", "boots", "Tall boots", "--category", "Feet", "--file", file, "--tag", "Winter")
        self.call("add", "snow", "Snow day", "--member", "boots")
        self.call("add", "looks", "Outfits", "--member", "snow")
        self.assertEqual(self.call("search", "WINTER")[0]["key"], "boots")
        self.assertEqual(self.call("search", "piece.blend")[0]["key"], "boots")
        self.assertEqual(self.call("check", "boots", file)[0]["status"], "unchanged")
        file.write_bytes(b"mock edit")
        self.assertEqual(self.call("check", "boots", file)[0]["status"], "changed")
        self.assertEqual(self.call("check", "snow", file)[0]["status"], "untracked")
        command = ["record", "boots", "Fixed heel", "--file", file, "--base", "Nova",
                   "--status", "tested", "--version", "v2", "--if-revision", "1",
                   "--tested", "Walk cycle", "--next", "Test a crouch"]
        self.assertEqual(self.call(*command)["revision"], 2)
        self.assertIn("error", self.call(*command, exit_code=2))
        self.assertEqual(self.call("check", "boots", file)[0]["status"], "unchanged")
        hit = self.call("show", "boots")
        self.assertEqual(hit["includedIn"], ["snow"])
        self.assertEqual(hit["entry"]["fits"][0]["revision"], "v2")
        self.assertEqual(self.call("search", "cycle", "crouch", "--base", "nova")[0]["key"], "boots")
        self.call("restore", "boots", "1", "--if-revision", "2")
        self.assertEqual(self.call("search", "--base", "Nova"), [])
        self.assertEqual(self.call("search", "heel")[0]["revision"], 3)
        self.assertEqual(self.call("stats")["edits"], 2)

    def test_fill_images_is_optional_and_dry_run_never_writes(self):
        file = self.root / "picture.json"
        item = {"title": "Desk", "key": "desk", "thumbnail": "data:image/webp;base64,UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA=="}
        file.write_text(json.dumps({"format": "vrdex.library/2", "items": [item]}), encoding="utf8")
        self.call("add", "desk", "Desk")
        self.assertEqual(self.call("import", file)["fillable"], ["desk"])
        self.assertEqual(self.call("import", file, "--fill-images", "--dry-run")["filled"], ["desk"])
        self.assertEqual(self.call("show", "desk")["revision"], 1)
        self.assertEqual(self.call("import", file, "--fill-images")["filled"], ["desk"])
        self.assertEqual(self.call("show", "desk")["revision"], 2)
        self.assertEqual(self.call("import", file, "--fill-images")["unchanged"], 1)

    def test_transfer_and_cli_dry_run(self):
        file = self.root / "catalog.json"
        self.call("add", "green", "Tree", "--category", "Nature")
        self.call("export", file)
        self.call("export", file, exit_code=2)
        self.assertTrue(self.call("import", file, "--dry-run", name="new")["dryRun"])
        self.assertEqual(self.call("stats", name="new")["items"], 0)
        self.assertEqual(self.call("import", file, name="new")["items"], 1)
        self.assertEqual(self.call("import", file, name="new")["unchanged"], 1)
        self.assertEqual(self.call("stats", name="new")["categories"], {"Nature": 1})
