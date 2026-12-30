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

    def test_record_picture_keeps_an_edit_reversible_and_rejects_stale_images(self):
        import base64
        picture = self.root / "thumbnail.webp"
        picture.write_bytes(base64.b64decode("UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD+JaQAA3AAAAAA"))
        self.call("add", "cap", "Cap", "--tag", "Mesh preview")
        command = ["record", "cap", "New preview", "--picture", picture]
        self.call(*command, exit_code=2)
        self.call(*command, "--if-revision", "1")
        photo = self.call("show", "cap")
        self.assertTrue(photo["hasPicture"])
        export = self.root / "with-image.json"
        self.call("export", export)
        thumbnail = json.loads(export.read_text(encoding="utf-8"))["items"][0]["thumbnail"]
        self.assertEqual(base64.b64decode(thumbnail.split(",")[1]), picture.read_bytes())
        self.assertNotIn("Mesh preview", photo["local"]["tags"])
        self.call(*command, "--if-revision", "1", exit_code=2)
        self.call("restore", "cap", "1", "--if-revision", "2")
        self.assertFalse(self.call("show", "cap")["hasPicture"])
        picture.write_bytes(picture.read_bytes() + b"EXIF" + bytes(4))
        self.call(*command, "--if-revision", "3", exit_code=2)
        self.assertEqual(self.call("show", "cap")["revision"], 3)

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

    def test_folder_check_distinguishes_shared_files_and_container_links(self):
        folder = self.root / "stock"
        pack = folder / "pack"
        pack.mkdir(parents=True)
        shared = pack / "rig.FBX"
        other = pack / "strap.blend"
        nearby = folder / "package"
        nearby.mkdir()
        loose = nearby / "new.unitypackage"
        image = folder / "texture.png"
        for path in [shared, other, loose, image, folder / "ignore.blend1"]:
            path.touch()
        self.assertIn("error", self.call("scan", folder, exit_code=2))
        self.assertFalse((self.root / "inventory").exists())
        intake = self.root / "intake.json"
        keys = ["one", "two", "set"]
        intake.write_text(json.dumps({
            "format": "wardrobe.intake/1",
            "items": [{"key": k, "title": k} for k in keys],
            "local": {"one": {"files": [str(shared)]}, "two": {"files": [str(shared)]},
                      "set": {"files": [str(pack)]}},
        }), encoding="utf-8")
        self.call("import", intake)
        stats = self.call("stats")
        report = self.call("scan", folder)
        self.assertEqual(report["unlinked"], [str(loose)])
        self.assertEqual((report["total"], report["direct"], report["viaFolder"]), (3, 1, 1))
        self.assertNotIn("linked", report)
        report = self.call("scan", folder, "--extension", ".PNG", "--include-linked")
        self.assertCountEqual(report["unlinked"], [str(loose), str(image)])
        links = {row["path"]: row for row in report["linked"]}
        self.assertEqual(links[str(shared)]["keys"], ["one", "two"])
        self.assertEqual(links[str(other)]["reference"], str(pack))
        self.assertIn("error", self.call("scan", folder, "--extension", "../../", exit_code=2))
        self.assertEqual(stats, self.call("stats"))

    def test_scan_reveals_new_and_revised_files_inside_an_existing_bundle(self):
        pack = self.root / "bundle"
        pack.mkdir()
        asset = pack / "glove.fbx"
        asset.touch()
        intake = self.root / "intake.json"
        intake.write_text(json.dumps({
            "format": "wardrobe.intake/1", "items": [{"key": "pair", "title": "Gloves"}],
            "local": {"pair": {"files": [str(pack)]}},
        }), encoding="utf8")
        self.call("import", intake)
        index = self.root / "before.json"
        self.call("scan", pack, "--save-index", index)
        original = index.read_bytes()
        self.assertEqual(self.call("scan", pack, "--since", index)["changes"], [])
        asset.write_bytes(b"new version")
        new = pack / "second.blend"
        new.touch()
        result = self.call("scan", pack, "--since", index)
        self.assertEqual(result["unlinked"], [])
        self.assertEqual(result["changes"], [
            {"path": str(asset), "keys": ["pair"], "status": "modified"},
            {"path": str(new), "keys": ["pair"], "status": "new"},
        ])
        for flags in [("--since", index, "--extension", "png"), ("--since", intake), ("--save-index", index)]:
            self.assertIn("error", self.call("scan", pack, *flags, exit_code=2))
        self.assertIn("error", self.call("scan", self.root, "--since", index, exit_code=2))
        self.assertEqual(index.read_bytes(), original)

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
