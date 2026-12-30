"""Storage behavior on disposable libraries. Do not load a developer's collection."""

from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from wardrobe import model, store


def example():
    return {
        "format": store.FORMAT,
        "items": [
            {"key": "cape", "title": "Rain cape", "category": "Layers", "stockVersion": "2.1",
             "fits": [{"base": "Lamp", "status": "fitted", "revision": "03", "notes": "Shorten the hem"}]},
            {"key": "lamp", "title": "Lantern", "category": "Lighting"},
        ],
        "groups": [
            {"key": "night", "title": "Night walk", "items": ["cape"], "groups": ["light"]},
            {"key": "light", "title": "Portable lights", "items": ["lamp"]},
        ],
        "local": {"cape": {"tags": ["local-tag"], "sources": ["local-source"], "files": ["local-file"],
                           "acquired": "local-date", "context": "local-context"}},
    }


class LibraryTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.folder = self.root / "library"
        with store.connect(self.folder) as db:
            store.ingest(db, example())

    def test_additive_import_preserves_edits_and_unions_new_links_only_once(self):
        data = example()
        data["local"]["cape"].update(context="replacement", tags=["extra"])
        data["items"].append({"key": "hat", "title": "Hat"})
        with store.connect(self.folder) as db:
            store.capture(db, "cape", {"summary": "Cleared the cuffs", "version": "04"},
                          base="lamp", state="tested")
            result = store.ingest(db, data, preview=True)
            self.assertEqual(result, dict(items=1, groups=0, unchanged=3, different=["cape"], enriched=1))
            self.assertEqual(len(store.cards(db)), 4)
            self.assertEqual(store.find(db, "cape")["revision"], 2)
            self.assertEqual(result, store.ingest(db, data))
            self.assertEqual(store.ingest(db, data)["enriched"], 0)
            card = store.find(db, "cape")
            self.assertEqual(card["entry"]["fits"], [
                dict(base="Lamp", status="tested", revision="04", notes="Shorten the hem")])
            self.assertEqual(card["entry"]["stockVersion"], "2.1")
            self.assertEqual(card["local"]["context"], "local-context")
            self.assertEqual(card["local"]["tags"], ["local-tag", "extra"])
            self.assertEqual(card["revision"], 3)

    def test_catalog_updates_keep_the_last_fit_searchable(self):
        with store.connect(self.folder) as db:
            store.capture(db, "cape", {"summary": "Moved clasp", "test": "Fastened hood", "next": "Test scarf"})
            prior = store.activity_index(db)
            self.assertEqual(prior["cape"]["lastRevision"], 2)
            data = example()
            data["local"]["cape"]["tags"].append("Mesh preview")
            data["local"]["lamp"] = {"tags": ["Mesh preview"]}
            store.ingest(db, data)
            self.assertEqual(store.activity_index(db), prior)
            self.assertEqual(store.history(db, "cape")[0]["origin"], "import")
            self.assertIn("Test scarf", store.edit_index(db)["cape"])
            self.assertNotIn("lamp", store.edit_index(db))
            store.save(db, "item", {"key": "bag", "title": "Crossbody"}, {}, 0,
                       {"summary": "Shortened the strap", "test": "Clears elbow"})
            self.assertIn("Clears elbow", store.edit_index(db)["bag"])

    def test_picture_repair_preserves_fit_membership_and_custom_images(self):
        image = "data:image/webp;base64,UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA=="
        data = example()
        data["local"]["cape"]["files"].append("snapshot.blend")
        for item in data["items"]:
            item["thumbnail"] = image
        for group in data["groups"]:
            group["cover"] = image
        data["groups"][0]["items"].append("lamp")
        data["items"][1]["fits"] = [{"base": "Nova"}]
        with store.connect(self.folder) as db:
            plan = store.ingest(db, data, preview=True)
            self.assertEqual(plan["fillable"], ["cape", "light"])
            self.assertEqual(store.find(db, "cape")["revision"], 1)
            result = store.ingest(db, data, fill_images=True)
            self.assertEqual(result["filled"], ["cape", "light"])
            self.assertEqual(result["different"], ["lamp", "night"])
            self.assertEqual(result["enriched"], 1)
            cape = store.find(db, "cape")
            self.assertEqual(cape["revision"], 2)
            self.assertEqual(cape["entry"]["thumbnail"], image)
            self.assertEqual(cape["local"]["files"], ["local-file", "snapshot.blend"])
            self.assertEqual(store.find(db, "night")["entry"]["cover"], "")
            self.assertEqual(store.find(db, "light")["entry"]["cover"], image)
            self.assertEqual(store.find(db, "lamp")["entry"]["fits"], [])
            self.assertNotIn("filled", store.ingest(db, data, fill_images=True))
            data["items"][0]["thumbnail"] = ""
            store.ingest(db, data, fill_images=True)
            self.assertEqual(cape, store.find(db, "cape"))
            store.restore(db, "cape", 1, 2)
            self.assertEqual(store.find(db, "cape")["entry"]["thumbnail"], "")

    def test_capture_restore_and_file_fingerprint(self):
        path = self.root / "coat.fbx"
        path.write_bytes(b"example")
        with store.connect(self.folder) as db:
            revision = store.capture(db, "cape", {"summary": "Changed sleeve", "version": "05",
                                     "test": "Full bend", "next": "Check the hood"}, [path],
                                     revision=1, base="River", state="tested")
            self.assertEqual(revision, 2)
            self.assertEqual(store.history(db, "cape")[0]["artifacts"], [store.fingerprint(path)])
            self.assertEqual(len(store.find(db, "cape")["entry"]["fits"]), 2)
            with self.assertRaises(store.Conflict):
                store.capture(db, "cape", {"summary": "Duplicate"}, revision=1)
            self.assertEqual(store.restore(db, "cape", 1, 2), 3)
            self.assertEqual(len(store.find(db, "cape")["entry"]["fits"]), 1)
            self.assertEqual([c["revision"] for c in store.history(db, "cape")], [3, 2, 1])
            self.assertEqual(path.read_bytes(), b"example")

    def test_stale_save_never_overwrites_another_window(self):
        with store.connect(self.folder) as first, store.connect(self.folder) as second:
            prior = store.find(first, "cape")
            store.capture(second, "cape", {"summary": "Changed hood"})
            second.commit()
            with self.assertRaises(store.Conflict):
                store.save(first, "item", prior["entry"], prior["local"], 1, {"summary": "Another edit"})
            self.assertEqual(store.history(first, "cape")[0]["summary"], "Changed hood")

    def test_import_rolls_back_earlier_rows_even_when_exception_is_caught(self):
        with store.connect(self.folder) as db:
            before = store.cards(db)
            data = {"format": store.FORMAT, "items": [
                {"key": "new", "title": "New entry"}, {"key": "night", "title": "Set reused as item"}]}
            with self.assertRaisesRegex(ValueError, "different record type"):
                store.ingest(db, data)
            self.assertEqual(before, store.cards(db))

    def test_no_dangling_steps_cycles_or_type_changes(self):
        with store.connect(self.folder) as db:
            light = store.find(db, "light")
            for field, values in (("items", ["missing"]), ("items", ["lamp", "lamp"]),
                                  ("groups", ["light"]), ("groups", ["night"]), ("groups", ["missing"])):
                with self.subTest(field=field, values=values), self.assertRaises(ValueError):
                    store.save(db, "group", {**light["entry"], field: values}, {}, 1, {"summary": "Edit"})
            for base, status in [("Nova", "tested"), ("", "planned")]:
                with self.assertRaises(ValueError):
                    store.capture(db, "light", {"summary": "Bad fit"}, base=base, state=status)
            self.assertEqual(light, store.find(db, "light"))

    def test_transfer_excludes_private_columns_and_every_history_revision(self):
        with store.connect(self.folder) as db:
            store.capture(db, "cape", {"summary": "local-summary", "project": "local-work",
                          "test": "local-result", "next": "local-next", "version": "local-version"})
            data = store.portable(db)
            self.assertNotIn("local-", json.dumps(data))
            self.assertEqual(set(data), {"format", "items", "groups"})
            self.assertIn("Shorten the hem", json.dumps(data))
        with store.connect(self.root / "destination") as db:
            store.ingest(db, data)
            self.assertEqual(store.portable(db), data)
            self.assertEqual(store.find(db, "cape")["local"], model.extra({}))
            self.assertEqual(len(store.history(db, "cape")), 1)

    def test_rejects_bad_transfer_values_and_unknown_fields(self):
        candidates = [
            {"format": "vrdex.library/2"}, {"format": "unknown"}, {"local": {"unknown": {}}},
            {"items": [{"title": "First"}]}, {"items": [None]}, {"groups": [True]},
            {"local": {"cape": {"unexpected": "field"}}}, {"other": "unexpected"},
        ]
        for key, value in (("key", "../here"), ("key", "bad/key"), ("fits", [{"base": "N", "status": "ok"}]),
                           ("thumbnail", "data:image/svg+xml,<svg>"), ("title", " "), ("title", "a" * 121),
                           ("sourceUrl", "file:///example"), ("sourceUrl", "https://example.org/a?x=1"),
                           ("sourceUrl", "https://example.org/orders/1"), ("order", "1")):
            data = deepcopy(example())
            data["items"][0][key] = value
            candidates.append(data)
        for candidate in candidates:
            with self.subTest(patch=candidate), self.assertRaises(ValueError):
                store._prepare({**example(), **candidate})

    def test_cannot_imply_a_file_is_verified_with_an_invalid_digest(self):
        with store.connect(self.folder) as db:
            for size, digest in [(-1, "0"*64), (5, "z"*64), (True, "0"*64), (1, "")]:
                with self.assertRaises(ValueError):
                    store.capture(db, "lamp", {"summary": "Bad proof", "artifacts": [
                        {"path": "test", "sha256": digest, "bytes": size}]})
            self.assertEqual(len(store.history(db, "lamp")), 1)

    def test_full_backup_includes_private_history_and_never_overwrites(self):
        dest = self.root / "backup.sqlite3"
        with store.connect(self.folder) as db:
            store.capture(db, "cape", {"summary": "Second revision"})
            with self.assertRaises(ValueError):
                store.backup(db, dest)
            self.assertFalse(dest.exists())
            db.commit()
            store.backup(db, dest)
            with self.assertRaises(FileExistsError):
                store.backup(db, dest)
            restored = sqlite3.connect(dest)
            restored.row_factory = sqlite3.Row
            try:
                self.assertEqual(store.cards(db), store.cards(restored))
                self.assertEqual(store.history(db, "cape"), store.history(restored, "cape"))
            finally:
                restored.close()

    def test_program_folder_is_never_a_library(self):
        with self.assertRaises(ValueError):
            store.home(Path(store.__file__).parent / "library")
